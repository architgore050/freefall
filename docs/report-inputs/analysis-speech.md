# Analysis — speech-layer failure modes (ANALYST-SPEECH)

Scope: failure modes at the **speech layer** of the Freefall system — the STT/TTS
models *and* how the harness wires them — based on SPEECH-BENCH-1
(`~/projects/ai-stack/evals/speech/RESULTS.md`, `results/*.json`, `bench_speech.py`),
summarised in `apps/freefall/docs/EVAL-RESULTS.md` §5, plus the product wiring in
`apps/freefall/src/freefall/voice.py` and the model inventory in
`speech/{README,MODELS,config.yaml}`. Read-only; no GPU used; the only new
computation was a CPU re-alignment of the stored LibriSpeech rows (method note
in FM-S2). All numbers below are CPU-only, single run on a machine shared with
other workstreams (RTFs conservative), unless stated.

**Product wiring reminder (what actually ships in Freefall today):**

- STT: Parakeet TDT 0.6B v2 int8 via sherpa-onnx `OfflineRecognizer`, CPU,
  4 threads, lazy-loaded on first transcribe, never unloaded (`voice.py:106-141`).
- Recording: `pw-record` child, open only between Enter-start and Enter-stop;
  no VAD, no wake word (`voice.py:59-103`). WAV deleted right after transcription.
- TTS: **Edge only** (`en-US-AriaNeural`, keyless unofficial endpoint), single
  path by user decision 2026-12-24; Piper class removed, no fallback
  (`voice.py:144-189`). Only the brain's `say`/`done` texts are spoken; actions
  are never narrated. Piper numbers in the bench therefore describe a
  *comparator*, not the product path — do not read Piper RTF as product latency.

Headline bench numbers (for reference throughout): Parakeet LibriSpeech WER
**1.98%** (79 err / 3992 words; 63 S / 11 D / 5 I; exact-match 74.5%, n=200);
Piper round-trip WER **22.1%** (exact 6/15), RTF 0.068; Edge round-trip
**14.8%** (exact 8/15), first-audio median **0.84 s**; synthetic commands
**9/10 exact, 3.6% WER**.

---

## STT failure modes

### FM-S1 — LibriSpeech 1.98% WER will not transfer to the user's real microphone, accent, or room

- **What:** The benchmark says "near-perfect transcriber"; the field condition
  (push-to-talk from a laptop mic, in a room, by one particular speaker saying
  short desktop commands) is a different distribution, and *every* axis that
  could degrade accuracy is absent from the test set.
- **Evidence:** `stt_libri.json` is LibriSpeech test-clean: read audiobooks,
  clean close-mic recordings, mostly native US readers, no noise, no reverb,
  no far-field, no disfluency/overlapping speech, no accented English sampled
  for this user. References spell numbers as words — **0 of 3992 reference
  tokens contain a digit** — so the set cannot measure digit handling at all
  (see FM-S3). Command/domain vocabulary (app names in spoken form, file
  paths, flags, person names) barely occurs; the text is 19th-century prose.
  Duration is also off-distribution: median utterance 6.0 s of continuous
  read prose vs 1–3 s spoken commands. The one model-dir sanity file
  (`stt_testwavs.json`, WER 0%, n=1) measures nothing beyond "the pipeline runs".
- **Cause:** Corpus–task mismatch, not model defect. Parakeet is a strong
  English read-speech transducer; 1.98% is a *floor* for clean read speech,
  not an expectation for hostel-room, far-field, Indian-English commands
  (the user's own voice was never recorded for this bench — commands were
  synthesised by Piper, see FM-M2).
- **Confirm / refute test:** Record 50–100 real commands from the actual user
  at the laptop mic (0.5 m / 1.5 m, quiet / fan-on), score WER *and* intent
  exact-match against what was said. If WER stays ≤3%, FM-S1 is refuted for
  this user/setup; the gap between that number and 1.98% is the true
  field penalty. (Consent-gated: this is the one test that needs the user's
  voice; it cannot be synthesised into existence.)
- **Implication:** Budget the UX for field WER several points above 1.98%:
  the brain (an LLM reading free text) absorbs most formatting noise, but
  low-redundancy content — names, paths, numbers (FM-S2/S3) — will need a
  repeat/clarify path. Nobody should quote "1.98%" as the expected
  transcription quality of a spoken command.

### FM-S2 — Where the 79 LibriSpeech errors actually are: rare names and spelling conventions, not common words

- **What:** Acoustic recognition of ordinary words is essentially solved at
  this WER; the residual errors concentrate in (a) rare proper nouns / foreign
  names, (b) the model "correcting" the reference edition's spelling to its
  own convention, and (c) compound-word spacing. A human listener — or the
  LLM brain — would call most of (b) and (c) correct.
- **Evidence:** Re-alignment of the 200 stored rows (difflib token alignment;
  reproduced the bench counts exactly: 63 S / 11 D / 5 I). Analyst-assigned
  categories over the 63 substitutions (±2 by category judgement):
  - **~20 proper-name / rare-word substitutions:** `thorkel→torkole`,
    `thorkel→torkle`, `emil→emile` (plus the one true content error
    `a meal→emile`), `margolotte→margolot`,
    `tonnay/charente→tonecharent`, `athenais→thene`, `innerlochy→innerlochie`,
    `lefrank→lefranc`, `jago→yago`, `meadowcroft's→metacroft's`,
    `rodolfo→rodolpho`, `louis→luis`, `zora→sora`, `here→harry`
    ("HERE HE WAS PLACED" → "Harry was placed"), `southey→southie`,
    `silvia→sylvia`, `chiaroscurist→curoscurist`, `alluvion→alluvian`.
  - **~10 spelling-variant substitutions** where ref and hyp differ only by
    US/UK convention: `color→colour` ×3 (+`colorists→colourists`),
    `honor→honour` reversed (`honour→honor`), `favor→favour`,
    `center→centre`, `travelers→travellers`, `gray→grey`,
    `dispatch→despatch`.
  - **~5 archaic-reference spellings** the model modernises: `shewd→showed`,
    `emerg'd→emerged`, `halloa→hullo`, `affrightened→affrighted`, `sate→sat`.
  - **~10 compound-spacing substitutions** (each paired with a D or I that
    completes the correctly-spaced word): `watermill→water`+INS `mill`,
    `horse power→horsepower` (DEL `power`), `court yard→courtyard`,
    `dust pan→dustpan`, `down stairs→downstairs`, `to morrow→tomorrow`,
    `school boys→schoolboys`, `whether tis→whether'tis`,
    `w j jenks→wj jencks` (initials spacing + spelling), `billygoat→spilly`+INS `goat`.
  - **Only ~6 plain function-word substitutions** (`a→the` ×3, `that→the`,
    `this→the`, `it→and`) and a handful of grammar normalisations
    (`should→would`, `has→is`, `seem→seemed`, `contained→containing`,
    `sweep→swept`, `towards→toward`, `woman's→women's`).
  Deletions (11) are mostly the spacing partners above (7 of 11); the two
  real content deletions are `meal` (→"Emile") and one function-word `he`.
  Insertions (5) are `mill`/`goat` spacing completions plus three smoothed
  function words (`is`, `a`, `that`). Errors are also thinly spread:
  149/200 utterances exact, and no utterance exceeds 3 errors; WER is flat
  across length (≤10 words 1.6%, >20 words 2.0%; >15 s n=19, WER 1.85%).
- **Cause:** (1) Transducer LM frequency prior: rare names have no prior
  support, so the model substitutes a phonetically-near common name.
  (2) The model's output spelling convention (it emits British `colour`/
  `favour`/`centre`) differs from each book's edition. (3) Compound
  tokenisation is genuinely ambiguous from acoustics ("horse power" vs
  "horsepower" sound identical) — these are not hearing failures at all.
- **Confirm / refute test:** For (b)/(c), re-score the same rows with a
  spelling-variant- and spacing-insensitive normaliser (fold `colour/color`,
  join/split compounds): if WER drops from 1.98% to ~1.2–1.4%, the acoustic
  error rate is lower than headline. For (a), a dictated-names probe
  (surnames, street names, `todo.md`-style filenames) spoken by a human
  directly measures the failure that matters for commands.
- **Implication:** For an assistant, the name/rare-word slice is precisely the
  load-bearing slice: users dictate *which file, which person, which app* —
  the low-redundancy tokens where STT is weakest and where the brain has no
  context to repair the error (contrast `should→would`, which the LLM ignores).
  Spelling/spacing "errors" should be explicitly excluded from any future
  field-WER headline, or field WER will overstate user-visible failure.

### FM-S3 — Numbers: LibriSpeech never tests them, and where tested the "error" is display formatting

- **What:** Parakeet writes digits/currency symbols (`three o'clock →
  3 o'clock`, `42 dollars and 50 cents → $42.50`, phone groups concatenated,
  `14:30 → 14.30` as two tokens). Scored against word-form references this
  counts as error; read by a human or an LLM it is usually *more* usable.
- **Evidence:** Round-trip rows #4–#8 in both `tts_piper.json` and
  `tts_edge.json` (see FM-T1 for the full breakdown) and the sole command
  miss in `commands.json` (`two plus two → 2 plus 2`, 2 of the set's only
  2 errors). In LibriSpeech itself the model mostly *preserves* word-form
  numbers when the prose context is word-form (`forty`, `eighteen eighty
  eight` correct in the stored hyps) — i.e. digitisation is context-driven
  and inconsistent, not a fixed style.
- **Cause:** The transducer was trained on punctuated/capitalised text with
  mixed number formats; surface form follows local context. Benchmark
  normalisation in `bench_speech.py` (lowercase `[a-z0-9']+` tokens) drops
  punctuation but cannot fold `42` ≡ `forty-two`.
- **Confirm / refute test:** Re-score round-trip + commands with a
  number-normalising scorer (expand digits/currency/times to word form
  before WER). Prediction: numbers-category WER collapses to ~0 (FM-T1).
  Refutation would be a row where the *digits themselves* are wrong
  (e.g. `5550148823` ≠ 555 014 8823) — none occur in the stored rows.
- **Implication:** Harmless for the LLM brain (it reads `2 plus 2` fine),
  harmful only if any downstream consumer exact-matches the transcript
  (grammar/command matching). Any future "command accuracy" number must
  state which side of this normalisation it is on, or it will move by
  points for non-acoustic reasons.

### FM-S4 — STT latency is fine; STT *load* and whole-utterance silence are the push-to-talk cost

- **What:** Decoding is ~25× faster than real time, so after the user stops
  recording the transcript arrives in well under a second — *if* the model is
  already loaded. The costs are the 2.6 s first-load stall and the fact that
  an offline recogniser returns nothing until the whole turn is decoded.
- **Evidence:** `stt_libri.json`: RTF overall 0.041, median 0.041, p95 0.049,
  max 0.055 (contended machine; idle-machine SMOKE value 0.027–0.032 per
  `speech/README.md`); median decode 0.245 s for a 6 s utterance, max 1.06 s
  for the longest (26.1 s). Load: 2.63 s first-in-process (page cache may be
  warm; SMOKE saw ~1.5 s). In `voice.py`, `_load()` runs lazily inside the
  first `transcribe()` call, so the first turn of a process pays import +
  load + decode with no feedback before the `you:` line prints; the model is
  then held for process lifetime (~1–2 GB RSS per `speech/README.md` /
  `MODELS.md` — the two disagree by 2×, itself worth a note). The
  `speech/config.yaml` lifecycle (load on first mic toggle, unload after
  300 s idle, `max_segment_s: 20` with Silero VAD segmentation) describes the
  `voice/` pipeline, **not** Freefall's loop, which implements neither
  segmentation nor unload: one `accept_waveform` of the entire recording
  (`voice.py:138-140`). Bench evidence says whole-clip decoding up to 26 s is
  acoustically fine (WER 1.85% over 15 s, n=19) and computationally trivial
  (≤1.1 s), but `MODELS.md`/`config.yaml` warn whole-clip decoding degrades
  beyond 15–20 s — that regime is simply unmeasured, and Freefall will feed
  it any rambling turn a user records.
- **Cause:** Offline (non-streaming) transducer by design; lazy load chosen
  to keep boot cheap; bare-bones loop skips the VAD/segmentation the model
  pack recommends.
- **Confirm / refute test:** Instrument one `voice_loop` session: time from
  Enter-stop to `you:` print on turn 1 vs turn 2 (predicts ~2.6 s + decode
  vs ~0.1–0.3 s), and WER on one >60 s dictated turn (unmeasured regime).
- **Implication:** Perceived voice latency is dominated by load (first turn /
  after any future unload) + LLM TTFT + TTS connect (FM-T3/T5), in series,
  all silent. Decode speed is not a problem to solve; *feedback during the
  silent gaps* is the missing piece (FM-E1).

---

## TTS failure modes

### FM-T1 — Numbers/dates in spoken answers: the audio is right, the round-trip score is wrong

- **What:** Every "numbers" error in both voices is the STT's digit
  formatting (FM-S3), not a TTS mispronunciation. A listener hears the
  correct amount/date/time; only the transcript comparison fails.
- **Evidence:** Category micro-WER (RESULTS.md / EVAL-RESULTS §5): numbers
  Piper 22.5% (1/4 exact) vs Edge 15.0% (2/4). Row-by-row (`tts_piper.json`,
  `tts_edge.json`): #5 `42 dollars and 50 cents` → hyp `$42.50` (both voices,
  identical: 3 deletions, zero substitutions — amount preserved); #6 phone
  number: Piper concatenates to `5550148823` (digits correct, grouping lost,
  2 DEL) while Edge's hyphens happen to tokenise to an exact match; #7
  `14:30 on the 24th of December 2026` → `14.30 on 24 December 2026` (Piper)
  / `14:30 on 24 December, 2026` (Edge) — time and date intact, `24th→24`
  and dropped `of` are formatting; #8 timer sentence exact in both.
  Plain category is identical across voices (2.6% = the single `three→3`
  error in #4): for ordinary prose the two voices are indistinguishable by
  this metric.
- **Cause:** Bench compares TTS audio (spoken form) → STT transcript (digit
  form) → source text (mixed form). The middle step's normalisation is
  charged to the TTS.
- **Confirm / refute test:** Human transcription of `audio/{piper,edge}/05-08`
  (kept on disk), or the number-normalising re-score from FM-S3. Either
  should show ~0 content errors for numbers in both voices.
- **Implication:** Do not pick a TTS voice, or tune spoken-answer formatting,
  based on the numbers-category WER. The real spoken-numbers risk to the
  *user* is the opposite direction: if the brain's `say` text contains
  `$42.50` or `14:30`, both TTS engines verbalise it correctly — the failure
  to watch is digits the TTS *reads as a unit* (years, decimals), which the
  current 15-sentence set barely samples.

### FM-T2 — URLs, paths, commands and flags read aloud are the dominant real TTS failure

- **What:** Neither voice renders code-bearing text intelligibly *as speech*:
  paths are spelled out token-by-token ("slash home slash user slash ai stack
  slash to do dot md"), flags are garbled (`--verbose` → Piper "for bose",
  Edge "Verbose" attached to "Pydest"), the scheme is verbalised
  (`https://…` → "http-colon slash slash …" / "https: …"). The user hears a
  slow, error-prone spelling of something that is on screen anyway.
- **Evidence:** URL/code-ish category: Piper **53.8%** (1/4 exact) vs Edge
  **35.9%** (1/4 exact) — this category alone contributes 21 of Piper's 33
  total errors and 14 of Edge's 22. Worst rows: Piper #9 (8 err, WER 80%:
  `https` → "httpds colon slash slash", `docs→doc`), #10 (5 err:
  `python3 -m pytest --verbose` → "Python 3 ampitest for bose" — the `-m`
  and `--verbose` are effectively lost), #11 (8 err, path + `TODO.md` →
  "to do dot md"). Edge is better but same shape: #10 → "Python 3M Pydest
  Verbose", #11 → 7 err with six inserted `slash` tokens. The one benign
  code row (#12, `x equals 42`) is exact in both because it is really a
  plain sentence. Punctuation-heavy is minor by contrast (Piper 6.2%,
  Edge 3.1%; worst single event is Piper inserting "the" in "Truly the
  incredible").
- **Cause:** General-purpose TTS text normalisation has no code expansion:
  symbols (`/`, `-`, `.`, `:`) are either named or swallowed depending on
  the engine, and flag-like tokens (`--verbose`, `-m`) are out-of-vocabulary
  for the phonemiser. Piper (small VITS; `en_US-lessac-medium`, research-only
  licence per `MODELS.md`) degrades harder than the neural Edge voice.
  Part of the WER is STT-side (see FM-M1: "httpds" may be Parakeet
  mishearing a correct "https"), but no plausible STT turns Piper's
  "ampitest for bose" into `pytest --verbose` — that part is TTS output.
- **Confirm / refute test:** Human listening/transcription of
  `audio/{piper,edge}/{09,10,11}`: can a listener write down the exact
  command/path from audio alone? Prediction: URL (Edge) mostly recoverable
  with effort, Piper flags/path not reliably. Divergence between human and
  Parakeet transcripts also sizes FM-M1's circularity.
- **Implication:** A desktop assistant's `say`/`done` texts will routinely
  contain paths, filenames, URLs and command fragments. Spoken verbatim,
  they are slow and partially unintelligible in *either* voice (Edge less
  bad). The screen text is doing the real work; speech should be expected
  to summarise ("I've opened the downloads folder"), not recite. That is a
  brain-prompt/formatting concern, flagged here as the implication — the
  speech layer cannot fix it by voice choice.

### FM-T3 — Edge first-audio latency is bimodal; the 10 s connect timeout has thin, single-session margin

- **What:** Warm connections answer in ~0.7–1.0 s; cold connects on this
  Wi-Fi took 6–8 s. The chosen `connect_timeout=10` s covers the observed
  worst case with only ~25% headroom, on the strength of n=15 from one
  session on one network.
- **Evidence:** `tts_edge.json` first-audio sorted:
  [0.67, 0.73, 0.74, 0.75, 0.76, 0.77, 0.82, **0.84 median**, 0.86, 0.88,
  0.90, 0.96, 1.01, **5.98, 8.00**]. 13/15 ≤1.01 s; the two outliers are the
  first sentence (5.98 s, evidently the cold connect of the run) and #7
  (8.00 s). With n=15, p95 (nearest-rank) *is* the max (8.00 s) — the p95
  figure in EVAL-RESULTS §5 carries no tail information. Total synth times
  show the same two outliers (6.32 s, 8.35 s vs 1.05–1.41 s for the rest).
  Bench used `connect_timeout=10, receive_timeout=60`
  (`bench_speech.py:293`); product chose 10 s / 20 s (`voice.py:33-34`),
  explicitly because the old ≤2.5 s bound false-fired on the 8.0 s outlier.
  Each utterance in both bench and product opens a fresh connection
  (per-`Communicate` in `voice.py:159-169`) — there is no warm-connection
  reuse to amortise the tail.
- **Cause:** Connection establishment (DNS/TLS/WebSocket handshake to an
  unofficial keyless endpoint) over lossy hostel Wi-Fi — the same network
  that collapsed mid-download during this very bench (RESULTS.md caveats)
  and that AGENTS.md §6 warns "association does not prove internet". The
  0.7–1.0 s cluster is the service+network warm cost; the tail is the network.
- **Confirm / refute test:** Log `first_audio_s` (or connect duration) per
  real `speak()` call across days/sessions (the bench audio + code make this
  a small standalone loop with `--skip-libri`). The quantity that matters is
  P(connect > 10 s) and P(connect > 2.5 s) over ≥100 samples on this Wi-Fi;
  n=15 cannot estimate either. A run with the network cable/Wi-Fi disabled
  also measures time-to-failure-warning (predicts the full 10 s of silence,
  FM-T4).
- **Implication:** Occasional 6–10 s of dead air before speech starts is
  expected behaviour on this network, and >10 s stalls will read as
  failures (false or real — indistinguishable to the user). The 10 s/20 s
  pairing is *adequate for the observed distribution* and correctly rejects
  the old 2.5 s bound, but it is fitted to the observed maximum of a tiny
  sample; treat the timeout question as open until multi-session data exists.

### FM-T4 — Edge offline = silent answer (the single-path failure mode), and the warning is easy to miss

- **What:** If the network or the unofficial endpoint is unavailable, the
  product speaks nothing. The text answer is on screen (good), a warning
  goes to stderr, and — after up to 10 s of waiting — the voice turn ends in
  silence. For a user operating by voice, silence is ambiguous: still
  thinking, crashed, or done?
- **Evidence:** `voice.py:144-189`: `speak()` catches all exceptions, prints
  `freefall voice: TTS failed (...); answer shown as text` to stderr, and
  returns; empty-audio case likewise. Docstring states the decision
  plainly: "the text answer is already on screen. A local fallback is a
  later step." Piper — the obvious offline fallback, bench-measured at
  RTF 0.068, load 0.45 s, ~200 MB, no network — is *not wired* in Freefall
  (it exists only in `speech/scripts/` and the bench). The bench itself
  never exercised this path: on exception it records `tts_edge.json`
  status=skipped and continues (`bench_speech.py:319-322`), so there is no
  measured time-to-warn or failure rate. Two aggravating details:
  (1) stderr is the only channel — in a terminal loop it is visible, in any
  served/island context it may be effectively invisible; (2) the failure is
  detected only after the connect timeout, so the offline experience is
  ~10 s of silence *then* silence (with a stderr line).
  Privacy asymmetry worth recording: STT is fully local, but every spoken
  `say`/`done` text — which can include on-screen-derived content — is sent
  to Microsoft's keyless endpoint. Actions are never narrated, which bounds
  but does not eliminate this. (Both the single-path choice and the timeouts
  were explicit user decisions 2026-12-24; this FM records the consequence,
  it does not re-litigate the decision.)
- **Cause:** Bare-bones single-path implementation (AGENTS.md §0: add
  fallbacks only when something breaks) + unofficial endpoint with no SLA,
  key, or health signal.
- **Confirm / refute test:** Block egress (Wi-Fi off / unroutable proxy) and
  run one voice turn end-to-end: measure Enter-to-warning time, confirm the
  text answer path is unaffected, and note whether the warning is visible in
  the actual UI the user watches. Refutation would be any user-visible,
  non-stderr signal — none exists in `voice.py` today.
- **Implication:** Voice mode silently degrades to text mode exactly when the
  network is bad — which, on this Wi-Fi, is a when-not-if. Severity is
  **high for voice-only expectation-setting** (the turn "worked" but said
  nothing), low for terminal users who read the answer anyway. Any future
  fallback (Piper) would also change FM-T2's calculus: Piper is worse on
  code but instant and offline.

### FM-T5 — Product playback waits for the *whole* synthesis; bench "first-audio" latency is never realised

- **What:** The bench measures time-to-first-audio-chunk for a streaming
  synthesis. The product buffers the entire MP3, writes a temp file, then
  starts `pw-play` — so the user waits for connect + full download before
  the first sound, every turn.
- **Evidence:** `voice.py:156-189`: `async for` collects all chunks into
  `buf`, `asyncio.run` returns, temp `.mp3` written, `subprocess.run(pw-play)`
  blocks until playback ends. Bench totals (`tts_edge.json`): median total
  synth ≈1.3 s for ~4–6 s of audio (RTF 0.40, network-bound), i.e. the
  buffering tax over first-audio (0.84 s median) is modest for short
  answers but grows linearly with answer length, and sits *in series*
  before playback rather than overlapped with it. `speak()` also blocks the
  brain loop for the full playback duration (`subprocess.run` without
  Popen handle), so the turn cannot proceed or be interrupted meanwhile
  (FM-E1). For scale: Piper synthesis of the same texts took 0.11–0.49 s
  per sentence (median ~0.24 s, RTF 0.068 contended / 0.035–0.045 idle) —
  for a 30 s spoken answer, buffered-Edge download (~12 s at RTF 0.40,
  if the network holds) vs Piper synth (~2 s) vs streamed-Edge (~0.84 s +
  overlap) are materially different dead-air budgets. (The 2-sentence live
  verification in SETUP_LOG, 2026-12-24 EDGE-TTS-DEFAULT, measured
  synthesis ~2.1 s before realtime playback — consistent with buffering.)
- **Cause:** Simplest possible playback path (whole-file MP3 through
  `pw-play`); streaming decode/playback was not built.
- **Confirm / refute test:** Time Enter→first-sound for a long `say` text
  (e.g. 150 words) in the real loop, vs the bench's first-audio for the
  skill — predicted gap ≈ total−first grows with length. Also confirm
  whether `pw-play` startup adds measurable delay after the temp file lands.
- **Implication:** Short confirmations ("Done.") feel fine (~1–2 s after the
  brain answers); long spoken answers front-load seconds of silence and
  cannot be skimmed/interrupted. If spoken answers get longer, this — not
  voice quality — becomes the perceived-latency problem.

---

## Metric failure modes (what the numbers cannot say)

### FM-M1 — Round-trip WER is circular: the same STT grades both TTS voices, and formatting dominates the score

- **What:** Round-trip WER (TTS audio → Parakeet → WER vs source) measures
  "Parakeet's opinion of synthetic speech, in Parakeet's formatting
  conventions" — not human intelligibility, and not speech quality (MOS).
  It errs in both directions at once.
- **Evidence:** (1) *Overstatement:* the entire numbers category (FM-T1) and
  most path insertions (`slash` ×5–6 per path, each counted) are errors a
  human listener trivially recovers from context; `TODO.md → "to do dot md"`
  is *more* recoverable by ear than the score suggests. (2) *Understatement /
  misattribution:* a round-trip error cannot be assigned — Piper "httpds"
  may be Piper mispronouncing `https` or Parakeet mishearing a correct
  "https"; only the audio (kept in `evals/speech/audio/`) can separate them.
  (3) *Quality blindness:* plain-category WER is identical for Piper and Edge
  (2.6% each) although the voices differ enormously in naturalness — the
  metric cannot see prosody, fatigue over a long answer, or listening effort,
  which are the main reasons a human would prefer one voice. (4) *Instability:*
  the same Piper set scored **16.8%** (exact 8/15) in an earlier run the same
  evening vs **22.1%** (exact 6/15) in the headline run (RESULTS.md;
  SETUP_LOG 2026-12-24 entries) — a 5-point swing from "a handful of unstable
  number/code sentences", i.e. ±several points run-to-run at n=15. The
  Piper-vs-Edge headline gap (22.1 vs 14.8) is carried almost entirely by the
  4 code-url sentences (FM-T2); for plain+numbers+punctuation the voices are
  within noise of each other. EVAL-RESULTS §5/§8 already carry the "proxy,
  not MOS" caveat — this FM records *how much* weight the number can bear.
- **Cause:** Self-evaluation loop (one STT model as the universal judge) +
  tiny fixed sentence set (n=15, categories of 3–4) + a scorer whose
  normalisation predates the question (FM-S3).
- **Confirm / refute test:** Two independent checks on the kept audio:
  (a) human transcription of all 30 wavs (Piper+Edge) — where human and
  Parakeet transcripts disagree, attribute the error; (b) a second,
  independent STT (e.g. a Whisper-family model, CPU) re-scoring the same
  wavs. If the Piper/Edge ranking flips or the gap vanishes under either,
  the headline ranking was metric artefact. A short human MOS/preference
  listen (5 sentences × 2 voices) would additionally price naturalness,
  which round-trip WER cannot.
- **Implication:** Quote round-trip WER only as "Parakeet-intelligibility on
  15 sentences, ±several points". The defensible conclusions from this bench
  are narrow: plain prose is fine in both voices; code-bearing text is bad
  in both, worse in Piper. Nothing here justifies a quality ranking for
  long-form listening.

### FM-M2 — The 90% command score is a synthetic-audio ceiling, not a field prediction

- **What:** Commands were generated by Piper (`tts_piper.py` voice,
  `en_US-lessac-medium`) and transcribed by Parakeet — clean studio TTS →
  clean STT, single canonical speaker, no room, no accent, no hesitation.
  9/10 exact (WER 3.6%, sole miss = digit formatting, FM-S3) says the
  *channel* works; it says almost nothing about a human speaking at a
  laptop mic.
- **Evidence:** `commands.json` + `bench_speech.py:324-338` (Piper synth →
  ffmpeg 16 kHz → Parakeet). Audio durations 1.0–3.0 s, perfectly enunciated,
  zero background. The phrases themselves are well-chosen desktop commands
  ("open the terminal", "screenshot the desktop", …) including one
  app-name case (`Firefox`, correct in both command and sentence sets) —
  but no filename/path is dictated, no number beyond `two plus two`, no
  short-function-word-only commands ("yes", "stop"), and no speaker
  variation whatsoever. TTS-clean audio is also acoustically *easier* for
  STT than human speech in specific ways: no breath noise, no coarticulation
  reduction, no mic-placement variance, level normalised by construction.
- **Cause:** No human command corpus was recorded (the only speaker whose
  commands matter is the user, and recording them is a consent-gated step
  that hasn't happened); Piper-in-the-loop was the available proxy.
- **Confirm / refute test:** Same test as FM-S1 (it subsumes this one):
  human-recorded commands at the real mic, scored by intent-exact-match.
  A cheaper intermediate: re-record the *same 10 phrases* through the laptop
  mic by 2–3 speakers and compare exact-match against 9/10.
- **Implication:** Plan the voice UX as if command recognition will
  sometimes fail in the field (repeat prompt, visible transcript — the loop
  does print `you: …`, FM-E1), regardless of the 90% synthetic figure.
  Conversely, the synthetic result does clear the plumbing: sample-rate
  path, resampling, decoder config and phrase vocabulary are all sound.

---

## End-to-end voice-loop gaps the numbers expose

### FM-E1 — No partials, no feedback, no barge-in: the loop is silent at every stage boundary

- **What:** Four of the five user-perceived latencies in a voice turn have
  no signal at all: recording level (nothing shown), transcription (silent
  until done, incl. possible 2.6 s load), brain thinking (seconds, silent),
  TTS connect+download (1–10 s, silent, FM-T3/T5). And once speech starts,
  it cannot be interrupted: playback blocks the loop to completion.
- **Evidence:** `voice.py` structure: Recorder's `pw-record` runs with
  stdout/stderr DEVNULL (no level metering in this loop — contrast the old
  island's RMS waveform, SETUP_LOG 2026-12-18); STT is `OfflineRecognizer`
  over the finished WAV (partials are architecturally impossible without a
  streaming recogniser + VAD, cf. `speech/config.yaml`'s Silero design for
  the other pipeline); `speak()` blocks on `asyncio.run` + `subprocess.run`
  with no handle retained. Two concrete hazards follow from the code:
  (1) pressing Enter during playback buffers a newline in stdin, which the
  next `ask("Press Enter to talk…")` will consume immediately — plausibly
  starting-and-stopping an accidental empty turn (needs confirmation; stdin
  buffering behaviour is the variable);
  (2) Ctrl-C during `brain.run` (the natural "stop talking" reflex) is
  caught in `voice_loop` and *exits the loop entirely* (`voice.py:263-265`)
  — interrupting speech and leaving the session are the same action.
  Mic-privacy posture is already decided and is **not** a gap: mic exists
  only between the two Enters, no wake word, no always-on listening
  (AGENTS.md hard rule 8), WAV deleted in a `finally` immediately after
  transcription (`voice.py:238-241`). The cost of that decision is paid in
  diagnosability, next FM.
- **Cause:** Bare-bones push-to-talk design (one recording = one turn) with
  offline models at both ends; streaming partials/barge-in would need the
  `voice/` pipeline's streaming architecture (which exists elsewhere in the
  repo with partials, sentence chunking and barge-in — SETUP_LOG
  2026-12-18T22:40 — but is explicitly not what Freefall's loop uses).
- **Confirm / refute test:** Scripted session: (a) press Enter mid-playback,
  observe whether an empty recording cycle fires; (b) Ctrl-C mid-playback,
  observe loop exit vs playback stop; (c) timestamp each stage boundary
  (Enter-stop → `you:` → first sound) for a warm and a cold turn to size the
  silent gaps. All three are observable in one terminal run, no new code.
- **Implication:** Users will judge voice responsiveness by dead air, not by
  RTF. The bench proves each stage is individually fast enough; the product
  risk is the *series sum of silences* (load → decode → TTFT → connect →
  buffered download → playback) with no interim signal and no way to say
  "stop". This is the largest UX gap the speech numbers expose, larger than
  any WER figure.

### FM-E2 — Deleted WAVs and stderr-only diagnostics: field speech failures are unreplayable

- **What:** The privacy decision (no raw audio retained, AGENTS.md rule 8)
  is correctly implemented — and it means that when transcription goes wrong
  in the field, there is nothing to replay, re-score, or attach to a bug
  report. The loop logs no audio levels either, despite the rule permitting
  RMS/peak metadata.
- **Evidence:** `voice.py:240-241` unlinks the WAV in `finally` (temp MP3
  likewise). What survives is only the printed transcript (`you: …`) — which
  is itself the suspect output when STT errs. Contrast the brain side,
  where AGENTS.md §2b mandates full model-I/O logging precisely so "why did
  the model do that" is diagnosable; the speech side of the same turn has
  no equivalent record (no RMS/peak, no duration, no load/decode timing, no
  TTS first-audio/total timing in any log). Recorder failures are also
  silent by construction: `pw-record` stderr is DEVNULL, `start()` never
  checks the child survived, and a failed/short capture surfaces only as
  "(nothing transcribed)" — indistinguishable from the user mumbling.
  (One bright spot: empty-audio and zero-size WAVs are handled without
  crashing, and any crash leaves the mic off — the safe default.)
- **Cause:** Privacy-first deletion (deliberate, correct) without the
  compensating metadata logging the rules already allow.
- **Confirm / refute test:** Mute/block the mic and run a turn: confirm the
  failure presents identically to a quiet-but-valid utterance. Then check
  what a log file would need (duration, RMS, peak, decode_s, load flag,
  TTS connect/total) to separate mic vs model vs network causes from one
  transcript line.
- **Implication:** Without even metadata, every field speech complaint
  ("it misheard me") is undiagnosable after the fact — user error, room
  noise, clipping, accent, and model error are indistinguishable. This
  directly slows FM-S1/FM-M2's confirm tests: the field corpus those tests
  need cannot be collected from normal operation, only from deliberate,
  consented recording sessions.

### FM-E3 — Long-turn segmentation: recommended by the model pack, unimplemented in the loop, unmeasured beyond 26 s

- **What:** `speech/MODELS.md` and `config.yaml` (`max_segment_s: 20`, Silero
  VAD) warn that whole-clip decoding degrades past 15–20 s and prescribe
  silence-split segmentation. Freefall's loop decodes the whole recording in
  one `accept_waveform`. For dictation-length turns this is an unmeasured
  risk; for command-length turns it is immaterial.
- **Evidence:** Bench: 19 utterances >15 s, WER 1.85%, exact 11/19, max
  26.1 s (decode 1.06 s) — no degradation visible *within* the tested range
  (`stt_libri.json`). Nothing in any results file covers >26 s. Memory is a
  non-issue (~230 MB per hour of float32 mono 16 kHz audio, and turns are
  seconds long); the risk is pure transducer long-form drift, which is
  exactly what the pack's warning is about.
- **Cause:** Manual push-to-talk endpointing replaced VAD segmentation
  (reasonable for commands); the pack's 20 s guidance was written for the
  streaming `voice/` pipeline and never re-validated for this loop.
- **Confirm / refute test:** One 60–90 s human dictation (consented session,
  FM-E2's caveat applies) scored against its transcript; WER vs the ≤26 s
  bench slice decides whether segmentation is needed or the warning is
  conservative for this model export.
- **Implication:** Low severity today (turns are commands), but it is the
  kind of failure that appears suddenly the first time someone dictates a
  paragraph — mid-turn garbling with no partials to show it happening
  (FM-E1) and no audio kept to diagnose it (FM-E2).

---

## Summary ranking (severity × likelihood in the product as wired)

| # | Failure mode | Severity | Likelihood | One-line evidence |
|---|---|---|---|---|
| FM-T4 | Edge offline → silent answer, stderr-only warning | High (voice-only UX) | Certain, eventually (hostel Wi-Fi) | `voice.py:177-182`; no Piper fallback wired |
| FM-E1 | Silent stage gaps; no barge-in; Ctrl-C exits loop | High (perceived latency) | Every turn | `voice.py` blocking `speak()`; offline STT |
| FM-T2 | Paths/URLs/flags spoken verbatim are garbled | Medium-high | Every code-bearing answer | Piper 53.8% / Edge 35.9% round-trip WER |
| FM-S1 | 1.98% WER ≠ field WER (accent/room/mic untested) | Medium-high | Certain gap, size unknown | LibriSpeech-only evidence; user voice never recorded |
| FM-M1/M2 | Circular/synthetic metrics overstate readiness | Medium (decision risk) | Already embedded in headline numbers | Piper 16.8%↔22.1% swing; Piper-generated commands |
| FM-T3 | Edge cold-connect tail vs 10 s timeout | Medium | ~13% of bench samples >1 s; >10 s unmeasured | first-audio [13× ≤1.01 s, 5.98, 8.00], n=15 |
| FM-T5 | Buffered playback: wait-for-full-download before first sound | Medium | Every long answer | `voice.py:165-187` vs bench first-audio |
| FM-S2 | Errors concentrate in rare names — the load-bearing tokens | Medium | ~20/79 errors are names | re-alignment of `stt_libri.json` |
| FM-S4 | 2.6 s cold STT load stall, silent | Low-medium | First turn per process | load 2.63 s; lazy `_load()` |
| FM-E2 | No audio/metadata retention → field faults undiagnosable | Low-medium (process) | Permanent until metadata logging added | WAV unlinked `voice.py:241` |
| FM-S3/T1 | Digit formatting counted as error | Low (LLM absorbs) | Every number | `$42.50`, `5550148823` rows |
| FM-E3 | >26 s whole-clip degradation unmeasured | Low today | First long dictation | pack warns >15–20 s; bench max 26.1 s |

**What the speech layer does not need fixing:** decode speed (RTF ~0.04,
27× headroom idle), plain-prose intelligibility in both voices (2.6%
round-trip, formatting only), the recording/sample-rate plumbing, and the
mic-privacy posture. The exposed risks are almost all at the seams —
network single-path TTS, code-bearing speech, silent serial latency, and
metrics that grade themselves — rather than inside either model.

## Sources

- `~/projects/ai-stack/evals/speech/RESULTS.md`; `results/{stt_libri,stt_testwavs,tts_piper,tts_edge,commands}.json`; `bench_speech.py`; kept audio under `evals/speech/audio/`.
- `~/projects/ai-stack/apps/freefall/docs/EVAL-RESULTS.md` §5 (and §8 speech caveats).
- `~/projects/ai-stack/apps/freefall/src/freefall/voice.py` (product wiring; timeouts at lines 29–34).
- `~/projects/ai-stack/speech/{README.md,MODELS.md,config.yaml}` (model inventory, licences, lifecycle/segmentation guidance for the `voice/` pipeline).
- SETUP_LOG entries 2026-12-24 (SPEECH-BENCH-1 partial + full-set rerun; EDGE-TTS-DEFAULT) for the 16.8% earlier Piper run and the live speak() timing.
- Analyst re-computation (this memo): token re-alignment of `stt_libri.json` rows reproducing bench counts 63 S / 11 D / 5 I exactly; category labels are the analyst's. First-audio/decode distributions recomputed from stored rows.
