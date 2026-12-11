import os,sys,urllib.request,json,time
T=os.environ["POPCORNPENGUINS_CLOUDFLARE_API_TOKEN"];A=os.environ["POPCORNPENGUINS_CLOUDFLARE_ACCOUNT_ID"]
key,cc=sys.argv[1],sys.argv[2]
body=(sys.argv[3] if len(sys.argv)>3 else "calibration "+key+" "+str(time.time())).encode()
r=urllib.request.Request(f"https://api.cloudflare.com/client/v4/accounts/{A}/r2/buckets/statbotics-site/objects/{key}",data=body,method="PUT",headers={"Authorization":"Bearer "+T,"Cache-Control":cc,"Content-Type":"application/octet-stream"})
print(key, urllib.request.urlopen(r).status)
