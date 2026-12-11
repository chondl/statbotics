| file | connection | n | phase | min | p10 | median | p90 | max |
|---|---|---|---|---|---|---|---|---|
| site /cdn-cgi/trace | new | 1 | dns | 3 | 3 | 3 | 3 | 3 |
| site /cdn-cgi/trace | new | 1 | tcp | 49 | 49 | 49 | 49 | 49 |
| site /cdn-cgi/trace | new | 1 | tls | 63 | 63 | 63 | 63 | 63 |
| site /cdn-cgi/trace | new | 1 | wait | 60 | 60 | 60 | 60 | 60 |
| site /cdn-cgi/trace | new | 1 | transfer | 0 | 0 | 0 | 0 | 0 |
| site /cdn-cgi/trace | new | 1 | ttfb | 174 | 174 | 174 | 174 | 174 |
| site /cdn-cgi/trace | reused | 29 | wait | 48 | 51 | 56 | 71 | 84 |
| site /cdn-cgi/trace | reused | 29 | transfer | 0 | 0 | 0 | 0 | 0 |
| site /cdn-cgi/trace | reused | 29 | ttfb | 48 | 51 | 56 | 71 | 84 |
| site html /teams | new | 1 | dns | 6 | 6 | 6 | 6 | 6 |
| site html /teams | new | 1 | tcp | 83 | 83 | 83 | 83 | 83 |
| site html /teams | new | 1 | tls | 84 | 84 | 84 | 84 | 84 |
| site html /teams | new | 1 | wait | 89 | 89 | 89 | 89 | 89 |
| site html /teams | new | 1 | transfer | 0 | 0 | 0 | 0 | 0 |
| site html /teams | new | 1 | ttfb | 262 | 262 | 262 | 262 | 262 |
| site html /teams | reused | 29 | wait | 53 | 58 | 69 | 119 | 143 |
| site html /teams | reused | 29 | transfer | 0 | 1 | 1 | 1 | 2 |
| site html /teams | reused | 29 | ttfb | 54 | 59 | 70 | 119 | 143 |
| data /cdn-cgi/trace | new | 1 | dns | 4 | 4 | 4 | 4 | 4 |
| data /cdn-cgi/trace | new | 1 | tcp | 36 | 36 | 36 | 36 | 36 |
| data /cdn-cgi/trace | new | 1 | tls | 45 | 45 | 45 | 45 | 45 |
| data /cdn-cgi/trace | new | 1 | wait | 40 | 40 | 40 | 40 | 40 |
| data /cdn-cgi/trace | new | 1 | transfer | 0 | 0 | 0 | 0 | 0 |
| data /cdn-cgi/trace | new | 1 | ttfb | 125 | 125 | 125 | 125 | 125 |
| data /cdn-cgi/trace | reused | 29 | wait | 38 | 40 | 44 | 67 | 93 |
| data /cdn-cgi/trace | reused | 29 | transfer | 0 | 0 | 0 | 0 | 2 |
| data /cdn-cgi/trace | reused | 29 | ttfb | 39 | 40 | 45 | 68 | 93 |
| data small team/254 | new | 1 | dns | 5 | 5 | 5 | 5 | 5 |
| data small team/254 | new | 1 | tcp | 53 | 53 | 53 | 53 | 53 |
| data small team/254 | new | 1 | tls | 86 | 86 | 86 | 86 | 86 |
| data small team/254 | new | 1 | wait | 71 | 71 | 71 | 71 | 71 |
| data small team/254 | new | 1 | transfer | 0 | 0 | 0 | 0 | 0 |
| data small team/254 | new | 1 | ttfb | 215 | 215 | 215 | 215 | 215 |
| data small team/254 | reused | 29 | wait | 54 | 58 | 69 | 86 | 130 |
| data small team/254 | reused | 29 | transfer | 0 | 0 | 0 | 0 | 1 |
| data small team/254 | reused | 29 | ttfb | 54 | 58 | 70 | 86 | 130 |

| file | connection | cache status counts | edges | protocols |
|---|---|---|---|---|
| site /cdn-cgi/trace | new | {'(none)': 1} | {'LAX': 1} | {'?': 1} |
| site /cdn-cgi/trace | reused | {'(none)': 29} | {'LAX': 29} | {'?': 29} |
| site html /teams | new | {'HIT': 1} | {'LAX': 1} | {'?': 1} |
| site html /teams | reused | {'HIT': 29} | {'LAX': 29} | {'?': 29} |
| data /cdn-cgi/trace | new | {'(none)': 1} | {'LAX': 1} | {'?': 1} |
| data /cdn-cgi/trace | reused | {'(none)': 29} | {'LAX': 29} | {'?': 29} |
| data small team/254 | new | {'HIT': 1} | {'LAX': 1} | {'?': 1} |
| data small team/254 | reused | {'HIT': 29} | {'LAX': 29} | {'?': 29} |

Slowest 3 samples by server wait per (file, connection):
- site /cdn-cgi/trace / new: None wait 60 ttfb 174  age=-
- site /cdn-cgi/trace / reused: None wait 84 ttfb 84  age=-; None wait 83 ttfb 83  age=-; None wait 74 ttfb 74  age=-
- site html /teams / new: None wait 89 ttfb 262 HIT age=-
- site html /teams / reused: None wait 143 ttfb 143 HIT age=-; None wait 129 ttfb 129 HIT age=-; None wait 122 ttfb 122 HIT age=-
- data /cdn-cgi/trace / new: None wait 40 ttfb 125  age=-
- data /cdn-cgi/trace / reused: None wait 93 ttfb 93  age=-; None wait 89 ttfb 90  age=-; None wait 69 ttfb 69  age=-
- data small team/254 / new: None wait 71 ttfb 215 HIT age=-
- data small team/254 / reused: None wait 130 ttfb 130 HIT age=-; None wait 118 ttfb 119 HIT age=-; None wait 89 ttfb 89 HIT age=-

Server wait by cache status (all files, ms): status n median p90 max
- data /cdn-cgi/trace (none): n=30 median 44 p90 67 max 93
- data small team/254 HIT: n=30 median 70 p90 85 max 130
- site /cdn-cgi/trace (none): n=30 median 57 p90 70 max 84
- site html /teams HIT: n=30 median 72 p90 119 max 143
