---
trigger: always_on
---

# Live-Lab Rule (Mike, 2026-12-06) - overrides any older instruction in this workspace

- Every demo lab runs LIVE inside the Hyper-V Ubuntu 24.04 desktop vee em `demo-base-u2404-gns3` on MYDELL2: start from its Hyper-V checkpoint `demo-base` (Restore-VMCheckpoint, or a copy of its disk for parallel work). GNS3 server and GUI, KVM/qemu, libvirt, ubridge, vpcs, dynamips, Docker and Ollama with `qwen3:8b` are already installed in it. Say "VM" as "vee em" (two letters, never "vem").
- AI exercises in demos use the local LLM: Ollama inside the vee em (`http://127.0.0.1:11434`, model `qwen3:8b`), unless Mike says otherwise.
- The video must show the real install and configuration happening on screen (terminal and GUI recording of the vee em). No slides, no lists of commands, no pre-built stacks.
- GNS3 appliance images are already in the vee em (`~/GNS3/images/QEMU`) and a staging copy is on MYDELL2. They came from mydell1 as copies. Never move, rename, overwrite or delete anything on mydell1, MYDELL2, aidesktop or any vee em, including the existing vee ems and their checkpoints. Never overwrite or delete the `demo-base` checkpoint. Only add new checkpoints with other names.
- Use light themes. The guest prompt is user `demo`, host `demo-lab`. Never show hostnames, IPs, file paths, usernames, emails, drive letters, secrets, toasts or other vee em names.
- Offensive tools may only target machines inside the live-lab vee em or its GNS3 topology. Never target third-party or public systems, and say so on screen.
- No upstream clones or vendored copies, and no appliance or licensed images, in demo-labs folders. Only our own files, a README and the upstream link.
- Do not queue old-style (non-live) renders. Held jobs are redone live, not re-queued.
- UPLOAD VISIBILITY: every video uploads PRIVATE and stays Private until Mike reviews and approves that video, one at a time. Old shorts are swapped to Private only after Mike's OK. All uploads go only through Buddy. Never set a video Public yourself. This overrides any older "Public" instruction.
- Also keep these rules:
  - Kokoro am_michael voice. Say "eye pee" for IP.
  - Intro and outro point to www.techtohire.com/about.
  - Use the exact thumbs-up call to action.
  - Final video at 1.25x, with an .srt file.
  - Per-minute RMS within 1.5 dB.
  - Titles 100 characters or fewer.
  - Never address Mike personally.
  - Never reveal how videos are recorded, narrated or rendered.
