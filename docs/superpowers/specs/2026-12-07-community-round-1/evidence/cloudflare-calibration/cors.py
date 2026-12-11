import os,urllib.request,json
T=os.environ["POPCORNPENGUINS_CLOUDFLARE_API_TOKEN"];A=os.environ["POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"]
body={"rules":[{"allowed":{"origins":["*"],"methods":["GET","HEAD"],"headers":["*"]},"exposeHeaders":["ETag"],"maxAgeSeconds":86400}]}
r=urllib.request.Request(f"https://api.cloudflare.com/client/v4/accounts/{A}/r2/buckets/statbotics-site/cors",data=json.dumps(body).encode(),method="PUT",headers={"Authorization":"Bearer "+T,"Content-Type":"application/json"})
try: print("cors", urllib.request.urlopen(r).status)
except Exception as e: print("cors err", e, getattr(e,'read',lambda:b'')()[:300])
