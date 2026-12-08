# Remote access: Cloudflare Tunnel + Access
1. Keep `APP_AUTH_MODE=password`.
2. On the host: `cloudflared tunnel login`, `cloudflared tunnel create printhub`.
3. Ingress rule: `hostname: print.example.com` -> `service: http://localhost:8088`, then a catch-all `http_status:404`.
4. `cloudflared tunnel route dns printhub print.example.com`, run it as a service.
5. Zero Trust dashboard -> Access -> Applications -> add `print.example.com`, allow only your e-mail addresses.
6. Test from mobile data: you must see the Access login first.

Over HTTPS the app can be installed as a PWA. Never tunnel ports 631 or 8090.
