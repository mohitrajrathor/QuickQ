# QuickQ promo — storylines

Spine for all three: one real multi-hop question from the eval set travels through the film —
q26 "When the primary Groq model is rate limited, what does QuickQ do, and where can an administrator see how often this happens?"
Real UI only (fresh captures of https://quickq.vercel.app after the NIM deploy). Real numbers only (eval/results).
Assumed: 40–55 s, 16:9 1920×1080 @30fps, no voiceover, free music bed + UI sound effects, silent-autoplay-safe titles (GitHub README).

## A. "Show your sources" — the result first  (RECOMMENDED: it proves the headline claim, cited answers, in the first 2 s)
Device: result first. Form: object-to-object chain — every shot ends on the thing that opens the next.
Viewer sees a finished, cited answer, then the camera pulls back through *how* it was made: the agent steps, the docs, the guardrail, the fallback, the admin console, the RAGAS scores.
- First 2 s: frame 0 is the live demo answer, mid-stream, with the citation chip [1] pulsing; the chip is clicked and opens the source snippet.
- Beats: hook (cited answer) → tension (same question to a bare LLM: confident, uncited, wrong, in a gray card) → reveal "QuickQ" title out of the citation chip → proof: upload doc · agent plans + searches (steps timeline draws) · injection attempt blocked · primary rate-limited → fallback badge → payoff: RAGAS faithfulness 0.986 lands as a physical number built from the 8 scored answers → claim "Answers you can check" → end card: logo + `quickq.vercel.app` + GitHub.
- Look: slate-50 ground, white product surfaces, indigo #6366F1 rationed to citations and the payoff; Inter; the one material is the citation chip itself.
- Sound: minimal electronic bed ~100 BPM; soft clicks on chips, a tick per agent step, a low thud on the number.

## B. "3 a.m. at the support desk" — a moment in someone's day
Device: a moment in someone's day. Form: one continuous take through the product.
A founder's inbox at 03:00 fills with the same customer question; they drop the docs into QuickQ, embed the bot, and by morning the questions are answered with citations; the camera never cuts, it travels dashboard → knowledge base → playground → API key → admin.
- First 2 s: a timestamp "03:04" and a stack of identical support emails sliding in.
- Beats: hook (inbox) → tension (pile grows) → reveal (QuickQ dashboard, "New chatbot") → proof: upload · ask · copy API key (curl runs) · admin KPIs → payoff: morning, the widget answering on a site → claim → end card.
- Look: dark-blue night ground that warms to slate-50 day; product in light mode.
- Sound: quiet ambient night → bright bed at dawn.

## C. "The numbers" — bold: a number lands, type carries the argument
Device: a number lands. Form: cut on the beat — giant kinetic type and color fields, each number earned by a 2-second real-UI clip.
0.986 faithfulness · 0.938 context recall · 100% refusal on unanswerable · 2.2 s p50 · 155 RPS · Lighthouse 99/100/100 · 244 tests · 3-tier fallback — each punches in on the beat, then the UI that produced it flashes behind it.
- First 2 s: "0.986" fills the frame, then splits into the 8 answers it was averaged from.
- Beats: hook (number) → 6 number/clip pairs → payoff (all numbers collapse into the admin console) → claim "Measured, not promised" → end card.
- Look: indigo and slate color fields alternating, huge Inter Display numerals, mono labels.
- Sound: punchy beat ~120 BPM, cuts on every bar.

Numbers will be refreshed from the full NIM-judged benchmark before building.
