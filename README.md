<img src="assets/hero.svg?v=3" alt="Arnav Kedare. Signals in, working systems out." width="100%">

I'm an Electronics and Telecommunication engineering student. I build applied machine learning around real signals and images, from EEG and cardiac MRI to audio, and I care about the parts around the model: filtering, calibration, interfaces and deployment. Most of what's below runs, and each project links to its code.

## Featured projects

### [NeuroGuard](https://github.com/arnavked/Epileptic-Seizure-Detection-Project-): EEG seizure detection

**Problem.** Finding a seizure that lasts seconds in hours of multi-channel EEG is slow, and fixed-threshold detectors raise false alarms because every patient's baseline differs.<br>
**Built.** An end-to-end prototype: notch and 0.5–40 Hz band-pass filtering, 2-second overlapping windows, a CNN-LSTM classifier, and a per-patient threshold based on median absolute deviation. A Flask API serves a Streamlit web app and a desktop app, and exports PDF reports.<br>
**Stack.** Python, TensorFlow/Keras, MNE-Python, SciPy, Flask, Streamlit, CustomTkinter.<br>
**Result.** The repo reports ROC-AUC 0.933 and sensitivity above 0.90 for the CNN-LSTM, on scalp EEG recordings in EDF format.

<img src="assets/projects/neuroguard.svg?v=3" alt="NeuroGuard pipeline: EEG file, filtering, windowing, CNN and LSTM, per-patient threshold, alert and PDF report" width="100%">

### [VRP-ScribFormer on ACDC](https://github.com/arnavked/VRP-ScribFormer-Research): cardiac MRI segmentation from scribbles

**Problem.** Outlining the chambers of the heart on an MRI normally needs every pixel labelled by an expert.<br>
**Built.** A PyTorch reproduction of VRP-ScribFormer (IEEE BIBM 2025) that trains from scribbles covering about 0.4% of the pixels, plus three extensions: class-specific prototypes, confidence-aware pseudo-labels and 2.5D context. Everything runs in one Kaggle notebook.<br>
**Stack.** Python, PyTorch.<br>
**Result.** 0.839 average Dice on 30 held-out volumes, below the paper's 0.907. It is one run, and the repo says plainly that it does not yet show the extensions help.

<img src="assets/projects/vrp-scribformer.svg?v=3" alt="Average Dice on ACDC: this reproduction 0.839, ScribFormer paper 0.888, VRP-ScribFormer paper 0.907" width="100%">

### [Timbre](https://github.com/arnavked/Timbre): headphone correction in the browser ([live](https://timbre-chi.vercel.app/))

**Problem.** Headphones are not flat, and correcting them usually means a system-wide equalizer, a black-box preset or one vendor's app.<br>
**Built.** A browser workbench: import a measurement, pick a target curve, auto-fit 4 to 10 peaking bands, edit them, hear the result live through an AudioWorklet, and export a `ParametricEQ.txt` profile for Equalizer APO, Peace or Wavelet. There is no backend, and audio never leaves the device.<br>
**Stack.** TypeScript, Vite, Web Audio API.<br>
**Result.** A Sennheiser HD 600 fitted to the Harman target went from 3.99 dB to 0.75 dB RMS error.

<img src="assets/projects/timbre.svg?v=3" alt="Sennheiser HD 600 against the Harman target: 3.99 dB RMS before correction, 0.75 dB after" width="100%">

### [Omni-LoRA](https://github.com/arnavked/Omni-Lora-): many personas, one model ([live](https://omni-lora.vercel.app))

**Problem.** Offering several assistant personalities usually means loading several models, which costs GPU memory.<br>
**Built.** One frozen 4-bit Qwen2.5-7B with three LoRA adapters that are swapped with `set_adapter()`, plus a hosted playground that streams from the Groq API through a Vercel edge function, so the API key stays on the server.<br>
**Stack.** Python, PEFT, 4-bit NF4 quantization, TypeScript, Vite, Vercel.

<img src="assets/projects/omni-lora.svg?v=3" alt="Omni-LoRA: prompt and persona, adapter swap, frozen 4-bit base model, streamed reply" width="100%">

### [Rehearsal](https://github.com/arnavked/Rehearsal): practice hard conversations ([live](https://rehearsal-azure.vercel.app))

**Problem.** Interviews and negotiations go better with practice, but realistic pushback is hard to get alone.<br>
**Built.** Five AI personas for interviews, negotiations and check-ins, feedback tied to your transcript, resume excerpts (up to three, found by keyword matching) that tailor interview questions, and delivery stats such as filler words. It has chat and voice modes and streams replies.<br>
**Stack.** TypeScript, Next.js, Vercel AI SDK, with Groq, Gemini or OpenAI models.

<img src="assets/projects/rehearsal.svg?v=3" alt="Rehearsal: scenario, resume excerpts, chat route, hosted model, feedback" width="100%">

### [ContextFlow](https://github.com/arnavked/Context_Flow): keep the context when work changes hands ([live](https://context-flow-eight.vercel.app))

**Problem.** Decisions and tasks get lost when someone misses a meeting or changes roles.<br>
**Built.** Meeting transcripts become Gemini-drafted recaps that a person reviews and approves before decisions and action items are saved, alongside a shared vault of text documents with keyword search that shows the source excerpt. It is a prototype: no sign-in and no semantic search yet.<br>
**Stack.** React, TypeScript, Vite, Express, PostgreSQL, Prisma, Gemini, Docker Compose.

<img src="assets/projects/context-flow.svg?v=3" alt="ContextFlow: transcript, Gemini recap draft, human review and approval, decisions and tasks in PostgreSQL" width="100%">

## Technical stack

| | |
|---|---|
| Machine learning | Python, TensorFlow/Keras, PyTorch, scikit-learn, PEFT and LoRA, 4-bit quantization |
| Signals and imaging | MNE-Python, SciPy, NumPy, digital filtering, Web Audio API, cardiac MRI segmentation |
| Web and backend | TypeScript, React, Next.js, Vite, Express, Flask, Streamlit, Plotly Dash |
| Data | SQL, PostgreSQL, Prisma, Power BI |
| Tooling | Git, GitHub Actions, Docker Compose, Vercel |

## Current focus

- **Learning:** embedded systems, the hardware end of the signals I process.
- **Building:** Rehearsal, with voice practice and delivery feedback.
- **Interested in:** AI agents and developer tools, and the engineering around them.

## GitHub activity

<img src="assets/activity.svg?v=3" alt="GitHub activity: public repositories, contributions, current streak and language mix" width="100%">

These numbers come straight from the GitHub API and refresh every six hours.

## Contact

[LinkedIn](https://www.linkedin.com/in/arnav-kedare-a50393373/) · [arnavked1703@gmail.com](mailto:arnavked1703@gmail.com) · [GitHub](https://github.com/arnavked)
