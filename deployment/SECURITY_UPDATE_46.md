# Update 46 - request limits (VAPT finding WAPT-03: no rate limiting on sign-in and password reset)

One new migration: `portal.0022_rate_hit` (a small table that counts requests). Copy files, `vone-manage migrate`, restart.

| Page | Limit | What the visitor sees |
|---|---|---|
| Password reset | 5 requests per Employee ID / e-mail per hour | The same "check your e-mail" page, but no mail is sent after the 5th |
| Password reset | 15 per real visitor address per hour, 150 for the whole site per 10 minutes | "Too many requests, wait about N minutes" (HTTP 429) |
| Register | same two limits | same page |
| Employee sign-in and Content Manager sign-in | 40 attempts per real visitor address per 10 minutes | "Too many requests" (429) |
| Sign-in, wrong passwords | existing lock-out per Employee ID (Content Manager > Sign-in Security) | unchanged |
| All e-mails | 5 per address per hour (existing) plus 300 per hour for the whole site | the mail is skipped and logged as "throttled" |

## About "real visitor address"
On this server every request arrives through the firewall as one private address (192.168.21.5). Per-address limits would
then block everybody, so they are **skipped whenever the address is private**. The per-Employee-ID, site-wide and e-mail
limits always work. To also get per-address limits, the firewall must keep the visitor's real address when it forwards to the
server (no source NAT for this site); nothing else needs to change, the app picks it up from nginx automatically.

## Settings (optional, in .env.production)
`VONE_EMAIL_LIMIT_PER_HOUR` (default 5 per address), `VONE_EMAIL_LIMIT_ALL_PER_HOUR` (default 300 for the whole site).

## Check
* Ask for a password reset 6 times for your own Employee ID: you get the normal page each time, but only 5 e-mails arrive.
* `vone-manage shell -c "from portal.models import RateHit; print(RateHit.objects.count())"` shows counts building up.
