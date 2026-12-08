NG FOCUSGUARD — VISUAL REFRESH V5.0

This refresh replaces the previous launcher layout with a new dashboard arrangement:
- Horizontal top navigation instead of the old left-hand sidebar.
- Large welcome/feature panel.
- Dedicated session-control card.
- Feature tiles and quick-start area.
- Live activity stream.

The gesture and speech engine is included as ng_focusguard.py. The camera HUD uses the same navy/cyan identity.

UPDATE EXISTING INSTALLATION
1. Close the old FocusGuard launcher and camera window.
2. Make a backup copy of your current project folder.
3. Extract this ZIP to a new folder first and inspect its contents.
4. Copy NG_FocusGuard_Launcher.py, ng_focusguard.py, requirements.txt, README_FIRST.txt and docs into your existing project folder, replacing those files when prompted.
5. Keep your existing .venv folder. It can be reused if its dependencies satisfy requirements.txt.
6. Start the new dashboard with:
   py -3.11 NG_FocusGuard_Launcher.py

FIRST RUN
- Click INSTALL / REPAIR COMPONENTS and wait until the status says READY TO LAUNCH.
- Click START. The camera and hand-tracking window opens separately.

CONTROLS
- Index finger: move Windows pointer.
- Thumb + index pinch: left click.
- Two fingers: scroll.
- Open palm: pause / cancel a pending draft.
- Fist: resume / confirm a pending draft.
- Ctrl+Alt+Shift+D: begin dictation after selecting a text field.
- Ctrl+Alt+Shift+Enter: commit a pending draft after rechecking context.
- Ctrl+Alt+Shift+X: discard a pending draft.
- Q or ESC in camera window: quit.

NOTES
- This remains a local Windows Python application, not a hosted web app or standalone EXE.
- Speech recognition sends audio to Google's online recognition endpoint after dictation is activated. Avoid private speech.
- This is a prototype. Test in a safe text field before use.
- Do not disable Windows Smart App Control or other security protections to run downloaded code.
