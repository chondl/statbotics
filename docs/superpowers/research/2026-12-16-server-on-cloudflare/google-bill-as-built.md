# Google's bill by service, 30 days to Wed 12-16

Output of `make bill-services DAYS=30` (from the deploy rig), read Wed 2026-12-16 10:45 PT:
gross spend before credits, in US dollars. The total is $20.60. It backs the as-built cost
in [the design](../../specs/2026-12-16-server-on-cloudflare-design.md).

```
+-------------------+-------+---------+
|      service      | gross | per_day |
+-------------------+-------+---------+
| Cloud Run         | 16.71 |   0.539 |
| Cloud Storage     |  2.78 |   0.093 |
| Artifact Registry |  0.54 |   0.018 |
| Cloud Build       |  0.48 |    0.06 |
| Cloud Scheduler   |  0.09 |   0.003 |
+-------------------+-------+---------+
```
