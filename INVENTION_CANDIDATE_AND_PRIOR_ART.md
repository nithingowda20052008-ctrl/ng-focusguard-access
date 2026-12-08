# NG FocusGuard — invention candidate and preliminary prior-art note

**Status:** Student prototype / invention hypothesis. This document is not a patentability opinion and does not establish novelty, inventorship, ownership, or freedom to operate.

## Chosen direction

**Context-verified gesture-assisted dictation for desktop input.**

The practical failure being addressed is unintended insertion of a speech-recognition result into the wrong application or text control after the user starts dictation. The system separates capture from commit and binds the pending draft to a Windows focus-context snapshot.

## Implemented technical workflow

1. The user focuses a text field in a destination application.
2. A global shortcut starts one short dictation session without taking focus away from the destination field.
3. The application records a context fingerprint comprising foreground window handle, process identifier, focused-control handle, caret window handle, and caret screen position when Windows exposes it.
4. Pointer/click/scroll gesture actions are temporarily gated while speech is being captured and while a transcript is pending.
5. The speech recognizer produces a candidate transcript held in a separate in-memory draft buffer. It is not copied to the clipboard or inserted at this stage.
6. The application compares the current focus fingerprint with the captured fingerprint. A mismatch rejects the draft.
7. The user reviews the candidate. A fist or a global commit shortcut requests insertion.
8. Immediately before insertion, the application repeats the context comparison. The text is pasted only if the same target context is still detected; otherwise it is rejected. An open palm or cancel shortcut clears the draft.

The implementation is conservative but not perfect: browser-rendered controls and custom applications may expose a shared child window handle for multiple text fields. The software warns that this API-level target check is not an infallible proof of the exact field.

## Candidate technical contribution to investigate

A two-stage input transaction that binds a speech draft to a captured desktop focus context, temporarily suppresses competing gesture-driven pointer actions during the transaction, and repeats the context comparison immediately before gesture-authorized insertion, rejecting the draft on detected focus drift.

That is a *claim hypothesis for research*, not a statement that the combination is new. The feature must be compared against full patent claims, prosecution histories, relevant national family members, and non-patent literature. A patent agent should assess whether the combination has an inventive step rather than being an obvious aggregation of known features.

## Preliminary prior-art references found in a public-web search (7 December 2026)

1. **US9182826B2, “Gesture-augmented speech recognition”** — priority date 21 November 2012; published/granted in 2015. It describes combining audible speech and hand gestures to adapt generated text, including punctuation, cursor movement, selection, capitalization, pause/resume, and application-specific actions. This is very close prior art against broad claims to “gesture + speech-to-text.”
   - https://patents.google.com/patent/US9182826B2/en
2. **US9240186B2, “Systems and methods for providing an electronic dictation interface”** — priority date 19 August 2011; granted 2016. It describes dictation UI integration with a target application and checking whether the target application interface is viable.
   - https://patents.google.com/patent/US9240186B2/en
3. **US20180028917A1 / US10678327B2, “Split control focus during a sustained user interaction”** — priority date 1 August 2016; published 1 February 2018; granted 2020. It describes maintaining a control-focus location while another pointer/focus is controlled during a sustained interaction. This is relevant to broad focus-lock terminology, even though its disclosed use case differs.
   - https://patents.google.com/patent/US20180028917A1/en
4. **US20230085330A1, “Touchless image-based input interface”** — describes camera-based gesture activation conditions and mappings to computer-control events.
   - https://patents.google.com/patent/US20230085330A1/en
5. **US20240402800A1, “Input Recognition in 3D Environments”** — describes using hand pose and occlusion classification, retaining/modifying gesture state and suppressing actions under occlusion.
   - https://patents.google.com/patent/US20240402800A1/en

This is a preliminary keyword-based screen, not an exhaustive search. It does not determine whether any cited patent is in force in India or whether its claims cover this prototype. It also does not prove that no other relevant application exists.

## Experimental plan for college demonstration

Use non-private sample text in Notepad and a browser text field. Run controlled trials in which (a) the destination focus is kept unchanged, (b) the user changes to another application after dictation begins, (c) the user changes to another text control, (d) the caret position changes, (e) hand tracking is temporarily interrupted, and (f) the user cancels. Report:

- valid insertions accepted;
- focus-drift events correctly rejected;
- wrong-target insertions (target: zero in the test set);
- false rejection rate;
- time from dictation end to review;
- time from confirmation to paste;
- performance difference between apps that expose caret HWND and those that do not.

Record only test outcomes and avoid storing real users' audio or private text. The prototype's Windows focus check has known API limitations; the report must show false accepts and false rejects if any occur.

## Indian patent process cautions

- Section 3(k) excludes a computer programme *per se* and algorithms; an app's feature list or UI alone is not enough. The actual technical problem, technical means, and demonstrated technical effect need assessment under the Patent Office's applicable CRI guidance.
- IP India's official Section 9 states that a complete specification is due within 12 months of the provisional filing date. If the 12-month deadline is missed, the application is treated as abandoned under the section. Verify the actual filing date immediately.
- New matter not supported by the original provisional description should not simply be added to that application. A registered patent agent/college IPR cell should review whether a separate application is needed and who should be named as inventor/applicant.

Official sources:
- https://www.ipindia.gov.in/acts/patent-act-1970/section-9
- https://ipindia.gov.in/resource/patents-resources-guidelines
- https://ipindia.gov.in/acts/patent-act-1970/section-10

## Do not claim

Do not state that this is the world's first, that no patent exists, that it is guaranteed patentable, or that the prototype eliminates all wrong-field insertion. The research result is a candidate technical difference that needs formal examination.
