# Evidence: bounded relaxation of automatic SIGN recognition

Status: EVIDENCE / EXPERIMENTAL. Owner: project owner / Codex. Date: 2026-11-27 Asia/Saigon.
Sources: owner reports repeated G01 and G02 missed; retained pre-change device log; new bounded camera capture; native and Python replay.
Purpose: ease segmentation and sparse-camera resampling with unchanged classifier/UNKNOWN rule.
Limits: no per-occurrence human truth/end labels; no accuracy/false-addition/duplicate/true-end latency acceptance. Gate unchanged.

## Why the message appeared

Pre-change retained log had8 completed regions,5 accepted events,2 insufficient-landmark abstentions and1 UNKNOWN rejection; a separate hand-loss rejection occurred before region completion. Those are unlabelled event counts, not5/8 accuracy. The two abstentions had7/9 raw camera samples over1.143/1.435s, but only2/30 nonzero tensor rows each. Resampler150ms gap limit was too strict for many ordinary adjacent tracked observations at measured camera cadence. Repeated gestures also reset the old400ms quiet timer when motion resumed before enough rest. Generic UI text obscured these different causes.

## Changes

| Condition | Before | After | Safeguard |
|---|---|---|---|
| Visible rest completion |400ms|250ms plus >=2 distinct quiet samples|Moving onset and minimum region checks unchanged|
| Natural repeated-sign cycle |No split unless400ms rest|>=2 visible quiet samples spanning>=120ms, then2 renewed moving observations can complete old region and retain the new one|A single quiet sample, missing hand or timeout cannot create this boundary|
| Adjacent both-tracked source samples |Interpolate only<=150ms|Allow<=250ms when no intervening source frame says this hand is missing|Per-hand interpolation only; source timestamps preserved|
| Observed tracking loss between endpoints |<=150ms|Unchanged<=150ms; longer/unbracketed gaps zero|No interpolation through long tracked-hand losses|
| Model/UNKNOWN|Locked three-fold SIGN argmax|Unchanged|UNKNOWN top1 still rejects; no probability/margin threshold tuning|
| Loss/stale/deadline|min350ms region, visible>=3, loss750ms, stale500ms, incomplete8s|Unchanged|Reject only, never auto accept; old/duplicate callbacks still rejected|
| Feedback |Generic incomplete-motion text|Different messages for hand loss, slow camera, missing boundary and short motion|No confidence UI|

This relaxes input/segmentation, not learned model weights. A more permissive segmentation/sampler can increase false additions or duplicate signs. Existing UNKNOWN and structural partial/missing-data rejection tests do not prove all everyday/partial gestures will be rejected. No production acceptance criteria were lowered to declare success.

## What actually ran

| Step | Actual command | Result / limit |
|---|---|---|
| Audit | `adb logcat -d -v monotonic -s DC_SIGN_AUTO:I AndroidRuntime:E` then UTF16-aware source/tensor audit | Observed2 abstentions with only2 nonzero rows; snapshot retained in current-rejections-utf8.log under auto-sign and before-log-audit.json here |
| Host | `powershell -NoProfile -ExecutionPolicy Bypass -File android_app/test.ps1` | PASS synthetic rest/cycle/old-vs-new regression, static/loss/stale/duplicate/deadline and existing suites |
| Build | `android_app\.local\gradle-8.13\bin\gradle.bat --no-daemon -p android_app :app:assembleDebug :app:assembleDebugAndroidTest` | PASS final; unchanged locked ensemble re-exported, no train/P03 read |
| Backup/install | `adb shell pm path vn.deafconnect.pilot`; pull rollback; `adb install -r android_app/app/build/outputs/apk/debug/app-debug.apk`; install app-debug-androidTest.apk | PASS main app updated, prior037634? APK preserved |
| Device tests | `adb shell am instrument -w -r -e class vn.deafconnect.pilot.SignPilotIntegrationTest,vn.deafconnect.pilot.MainAutoSignReturnTest,vn.deafconnect.pilot.VslOnDeviceParityTest,vn.deafconnect.pilot.VslStreamingStabilizerTest vn.deafconnect.pilot.test/androidx.test.runner.AndroidJUnitRunner` | PASS8 tests, including adjacent tracked200ms interpolation, explicit lost intermediate frame remaining zero, long-gap zero, cycle-evidence import, duplicate/stale return checks. Fixtures, not gesture quality |
| Identity | Pull installed base.apk; SHA256 and ZIP candidate hash | PASS installed equals built; model740ef7? unchanged |
| Route | Main launcher ? Giao tiep ? Ky hieu; UIAutomator dump | PASS automatic screen, one overall return button, no per-sign start/end |
| Capture | `adb logcat -v monotonic -s DC_SIGN_AUTO:I DC_VSL:I DC_VSL_LABEL:I AndroidRuntime:E`;40s `screenrecord --size 720x1600 --bit-rate 4000000 --time-limit 40` + start/end markers; pull | Captured live.log/live.mp4; operator reports difficulty with both G01/G02 but individual events are unlabelled |
| Same-source counterfactual | `python AI_edge/vsl/replay_relaxed_sign.py android_app/build/relaxed-sign/live.log android_app/build/relaxed-sign` | PASS2 complete regions, native/Python tensors exact, labels agree; old-vs-new sampler on the SAME new regions, not old-vs-new full app accuracy |
| True quality/latency | NOT_RUN | Human-labeled scripted partial/static/everyday/continuous signs, misses/false/duplicate counts and true-end p50/p95 unavailable |

## Same-source findings

- Region `fb8881eb-0573-46cd-9580-dc64509aaae3`: raw7; old/new nonzero tensor rows24/30; old/new decisionsG02/G02; tensor error0.0; human truth UNLABELED.
- Region `e90260f0-f085-423e-a555-7e6921612b82`: raw5; old/new nonzero tensor rows3/30; old/new decisionsinsufficient_landmarks/G01; tensor error0.0; human truth UNLABELED.

In particular one5-source-frame region would abstain under the old sampler (3/30 nonzero), while new sampling yields30/30 and G01. This proves data-availability recovery on that source, not semantic correctness or improved accuracy. No P03, U-C or label-based threshold tuning.

## Files / identity

Modified VslOnlineSignSegmenter.java (configurable old profile for replay, bounded rest and connected cycles), SignRegionResampler.java (adjacent tracked-only250ms rule), AutoSignActivity.java (specific feedback/raw source logging/completion evidence), ProductActivity.java (accept typed cycle evidence), native/device tests and package_sign_pilot.py metadata. verify_sign_pilot_capture.py gains optional gap parameter default150 to preserve historical behavior. New replay_relaxed_sign.py CLI and separate evidence directory retain earlier results.

Installed APK SHA256 `6da4f9e65d93427e72d059eddff3f9ab540a16f6a0d681e7aa18b370bdd8257b`.

Candidate model SHA256 `740ef7ffccfbd89a531fcd8658ebcb77adda8df52b08d57ec6d84ad5bfe83c1b` unchanged.

Rollback APK SHA256 `0376347c346ca9ee71fd6e92f8f95d8dcdd6b5dc06f5a814968a8136f7dbb0c3`; restore with `adb install -r android_app/build/relaxed-sign/rollback-before-relax.apk`.

Artifacts: build-final.log, host-tests.log, device-tests.log, before-log-audit.json, installed_hashes.json, live.log/live.mp4, same-source-replay.json, ui-auto.xml. Data/sign-review/selection locks unchanged. This is an owner-requested experimental relaxation; release gate remains pending.
