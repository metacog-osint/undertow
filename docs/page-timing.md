# Page timing

Measured 24 Dec 2026 on the live site (`https://undertow.theintelligence.company/`), clean headless Chrome driven by
Playwright, three loads each at a 1280 x 900 desktop viewport and a 390 x 844 phone viewport (device scale factor
2.5), a cold context per load, 2.5 s of idle after `load`. "Main-thread blocked" sums the stalls above 50 ms seen by a
`MessageChannel` heartbeat.

| Viewport | DOMContentLoaded | load | First contentful paint | Main-thread blocked | Transfer | Requests |
|---|---|---|---|---|---|---|
| Desktop | 390 to 468 ms | 416 to 506 ms | 416 to 1,440 ms (median 488) | 252 to 365 ms | 142 to 143 KB | 15 |
| Phone | 321 to 476 ms | 345 to 498 ms | 340 to 492 ms | 79 to 247 ms | 142 to 143 KB | 15 |

No console errors and no response with status 400 or above in any of the six loads. The first desktop load's slow
first paint was not repeated in the next two.
