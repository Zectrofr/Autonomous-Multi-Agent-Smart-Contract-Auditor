# Generation model comparison, 7B vs 14B (rebuilt from the runs' records by agent.compare)

Runs `demo-p3b`, `demo-p5-14b`, `demo-p5-fix-14b`: same 36 targets and budget per run; job outcome = strongest try; 'pending review' = every fresh replay violated on an unreviewed recipe (UNCONFIRMED, never CONFIRMED).

| model | run | jobs | replays violated (jobs) | CONFIRMED (jobs) | pending review (jobs) | replays violated (tries) | recorded outcome differs | rejected proposals | compile failed | env failures | attempts | tokens (prompt+completion) | wall min |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| qwen2.5-coder:7b | demo-p3b | 36 | 3 | 1 | 2 | 5 | 1 | 23 | 20 | 6 | 116 | 104,500+25,866 | 25.7 |
| qwen2.5-coder:14b | demo-p5-14b | 36 | 5 | 1 | 4 | 10 | 4 | 41 | 5 | 3 | 115 | 109,924+24,144 | 67.9 |
| qwen2.5-coder:14b | demo-p5-fix-14b | 36 | 6 | 1 | 5 | 8 | 5 | 7 | 8 | 0 | 113 | 142,698+24,787 | 76.2 |
