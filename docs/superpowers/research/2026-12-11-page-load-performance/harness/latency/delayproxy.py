#!/usr/bin/env python3
"""A SOCKS5 proxy that adds round-trip time to every byte of every TCP connection.

Strand G, part 2. Chromium is pointed at it with --proxy-server=socks5://127.0.0.1:PORT
and --disable-quic. The proxy does not terminate TLS: it relays the encrypted stream,
holding each chunk for half the added round trip in each direction, so the TCP connect,
the TLS handshake, every request and every response cost the added round trip exactly
as a longer link would. An optional shared bandwidth limit per direction models the
visitor's access link (one queue for all connections, like a real bottleneck).

What it does not model: packet loss and retransmission, TCP slow start and congestion
control at the longer round trip (the proxy's own connection to the edge runs at the
real, short round trip and the proxy buffers what it receives), jitter, QUIC/HTTP/3
(UDP is refused, so Chromium must run with --disable-quic), and the DNS lookup round
trip (the proxy resolves names through the container's resolver; Chromium sends names,
not addresses, over SOCKS5).

  python3 delayproxy.py --port 18950 --add-rtt-ms 68 [--down-mbit 9 --up-mbit 2]
        [--log FILE] [--status FILE]
  python3 delayproxy.py --self-test       (loopback only: echo server + proxy)

--status writes the settings as JSON once listening (the runner refuses to start if they
do not match the profile it was asked for). --log writes one JSON line per connection:
host, port, upstream connect ms, bytes each way, open and close times.
"""
import argparse
import asyncio
import json
import socket
import struct
import sys
import time

CHUNK = 64 * 1024
SLICE = 16 * 1024  # bandwidth-limited writes are cut to this size, for fairness


class Link:
    """One direction of the visitor's access link: a fixed one-way delay and an optional
    shared serialisation rate (a FIFO bottleneck shared by every connection)."""

    def __init__(self, one_way_s, mbit):
        self.one_way_s = one_way_s
        self.rate = mbit * 1e6 / 8 if mbit else 0.0  # bytes per second, 0 = unlimited
        self.next_free = 0.0

    def serialise(self, n):
        """Return when n bytes, queued now, have left the bottleneck."""
        now = time.monotonic()
        if not self.rate:
            return now
        # Up to 5 ms of idle credit, so a late wake-up of the event loop does not lose
        # link time (without it, a 1 MB transfer ran about 14% under the limit).
        start = max(now - 0.005, self.next_free)
        self.next_free = start + n / self.rate
        return self.next_free


async def pump(reader, writer, link, counter, key):
    """Relays reader -> writer. Each chunk is released one_way_s after it was read (and
    after its turn on the shared link), in order. Reading continues while earlier chunks
    are held, so pipelined data keeps flowing as on a real link."""
    q = asyncio.Queue()

    async def read_side():
        try:
            while True:
                data = await reader.read(CHUNK)
                q.put_nowait((time.monotonic() + link.one_way_s, data))
                if not data:
                    return
        except (ConnectionError, OSError):
            q.put_nowait((time.monotonic(), b""))

    async def write_side():
        try:
            while True:
                release, data = await q.get()
                delay = release - time.monotonic()
                if delay > 0:
                    await asyncio.sleep(delay)
                if not data:
                    if writer.can_write_eof():
                        writer.write_eof()
                    return
                for i in range(0, len(data), SLICE if link.rate else len(data)):
                    piece = data[i : i + (SLICE if link.rate else len(data))]
                    done = link.serialise(len(piece))
                    wait = done - time.monotonic()
                    if wait > 0:
                        await asyncio.sleep(wait)
                    writer.write(piece)
                    counter[key] += len(piece)
                await writer.drain()
        except (ConnectionError, OSError):
            pass

    await asyncio.gather(read_side(), write_side())


def nodelay(writer):
    sock = writer.get_extra_info("socket")
    if sock is not None:
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass


class Proxy:
    def __init__(self, add_rtt_ms, down_mbit, up_mbit, log_path):
        one_way = add_rtt_ms / 2000.0
        self.add_rtt_s = add_rtt_ms / 1000.0
        self.down = Link(one_way, down_mbit)  # edge -> browser
        self.up = Link(one_way, up_mbit)  # browser -> edge
        self.log = open(log_path, "a", buffering=1) if log_path else None
        self.t0 = time.monotonic()

    async def handle(self, creader, cwriter):
        nodelay(cwriter)
        opened = time.monotonic()
        rec = {"open_ms": round((opened - self.t0) * 1000, 1)}
        uwriter = None
        try:
            # Greeting: VER, NMETHODS, METHODS. Answered at once: this exchange is the
            # proxy protocol's own overhead and has no counterpart on a real link.
            ver, n = await creader.readexactly(2)
            await creader.readexactly(n)
            if ver != 5:
                return
            cwriter.write(b"\x05\x00")
            await cwriter.drain()
            ver, cmd, _, atyp = await creader.readexactly(4)
            if atyp == 1:
                host = socket.inet_ntop(socket.AF_INET, await creader.readexactly(4))
            elif atyp == 3:
                (ln,) = await creader.readexactly(1)
                host = (await creader.readexactly(ln)).decode()
            elif atyp == 4:
                host = socket.inet_ntop(socket.AF_INET6, await creader.readexactly(16))
            else:
                return
            (port,) = struct.unpack("!H", await creader.readexactly(2))
            rec.update(host=host, port=port)
            if cmd != 1:  # only CONNECT; UDP ASSOCIATE (QUIC) is refused
                cwriter.write(b"\x05\x07\x00\x01" + b"\x00" * 6)
                await cwriter.drain()
                rec["refused"] = "command %d" % cmd
                return
            t = time.monotonic()
            try:
                ureader, uwriter = await asyncio.open_connection(host, port)
            except OSError as e:
                cwriter.write(b"\x05\x04\x00\x01" + b"\x00" * 6)
                await cwriter.drain()
                rec["error"] = str(e)[:120]
                return
            rec["upstream_connect_ms"] = round((time.monotonic() - t) * 1000, 1)
            nodelay(uwriter)
            # The TCP handshake on the longer link: one added round trip before the
            # browser learns the connection is up.
            await asyncio.sleep(self.add_rtt_s)
            cwriter.write(b"\x05\x00\x00\x01" + b"\x00" * 6)
            await cwriter.drain()
            counter = {"up_bytes": 0, "down_bytes": 0}
            await asyncio.gather(
                pump(creader, uwriter, self.up, counter, "up_bytes"),
                pump(ureader, cwriter, self.down, counter, "down_bytes"),
            )
            rec.update(counter)
        except (asyncio.IncompleteReadError, ConnectionError, OSError) as e:
            rec.setdefault("error", type(e).__name__)
        finally:
            rec["close_ms"] = round((time.monotonic() - self.t0) * 1000, 1)
            for w in (cwriter, uwriter):
                if w is not None:
                    try:
                        w.close()
                    except Exception:
                        pass
            if self.log:
                self.log.write(json.dumps(rec) + "\n")


async def serve(args):
    proxy = Proxy(args.add_rtt_ms, args.down_mbit, args.up_mbit, args.log)
    server = await asyncio.start_server(proxy.handle, "127.0.0.1", args.port)
    if args.status:
        with open(args.status, "w") as f:
            json.dump(
                {
                    "port": args.port,
                    "add_rtt_ms": args.add_rtt_ms,
                    "down_mbit": args.down_mbit,
                    "up_mbit": args.up_mbit,
                    "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                },
                f,
            )
    print("delayproxy on 127.0.0.1:%d, add %g ms round trip, down %s Mbit/s, up %s Mbit/s"
          % (args.port, args.add_rtt_ms, args.down_mbit or "unlimited", args.up_mbit or "unlimited"), flush=True)
    async with server:
        await server.serve_forever()


async def self_test():
    """Loopback only. Checks the added round trip on CONNECT and on an echo, and the
    bandwidth limit, against an echo server on 127.0.0.1."""

    async def echo(r, w):
        nodelay(w)
        try:
            while True:
                d = await r.read(CHUNK)
                if not d:
                    break
                w.write(d)
                await w.drain()
        finally:
            w.close()

    async def bulk(r, w):
        await r.read(1)
        w.write(b"x" * 1_000_000)
        await w.drain()
        w.close()

    es = await asyncio.start_server(echo, "127.0.0.1", 0)
    bs = await asyncio.start_server(bulk, "127.0.0.1", 0)
    eport = es.sockets[0].getsockname()[1]
    bport = bs.sockets[0].getsockname()[1]
    ok = True
    for add, down in ((0, 0), (50, 0), (100, 8)):
        proxy = Proxy(add, down, 0, None)
        ps = await asyncio.start_server(proxy.handle, "127.0.0.1", 0)
        pport = ps.sockets[0].getsockname()[1]

        async def via(port):
            r, w = await asyncio.open_connection("127.0.0.1", pport)
            nodelay(w)
            w.write(b"\x05\x01\x00")
            await w.drain()
            await r.readexactly(2)
            t = time.monotonic()
            w.write(b"\x05\x01\x00\x03\x09localhost" + struct.pack("!H", port))
            await w.drain()
            rep = await r.readexactly(10)
            return r, w, rep, (time.monotonic() - t) * 1000

        r, w, rep, conn_ms = await via(eport)
        rtts = []
        for _ in range(5):
            t = time.monotonic()
            w.write(b"ping")
            await w.drain()
            await r.readexactly(4)
            rtts.append((time.monotonic() - t) * 1000)
        w.close()
        rtt = sorted(rtts)[2]
        line = "add %3d ms: CONNECT reply %.1f ms, echo round trip median %.1f ms" % (add, conn_ms, rtt)
        good = rep[1] == 0 and abs(conn_ms - add) < 8 + add * 0.05 and abs(rtt - add) < 8 + add * 0.05
        if down:
            r, w, rep, _ = await via(bport)
            t = time.monotonic()
            w.write(b"g")
            await w.drain()
            n = 0
            first = None
            while True:
                d = await r.read(CHUNK)
                if not d:
                    break
                if first is None:
                    first = time.monotonic()
                n += len(d)
            secs = time.monotonic() - first
            mbit = n * 8 / secs / 1e6
            line += "; 1 MB at %.2f Mbit/s (limit %g)" % (mbit, down)
            good = good and n == 1_000_000 and abs(mbit - down) < down * 0.1
            w.close()
        print(("PASS " if good else "FAIL ") + line)
        ok = ok and good
        ps.close()
    es.close()
    bs.close()
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18950)
    ap.add_argument("--add-rtt-ms", type=float, default=0.0)
    ap.add_argument("--down-mbit", type=float, default=0.0)
    ap.add_argument("--up-mbit", type=float, default=0.0)
    ap.add_argument("--log")
    ap.add_argument("--status")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        sys.exit(0 if asyncio.run(self_test()) else 1)
    asyncio.run(serve(args))


if __name__ == "__main__":
    main()
