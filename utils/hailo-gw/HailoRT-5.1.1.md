# HailoRT 5.1.1: the original setup, and going back to it

A companion to `Manual.md`. HailoRT 5.1.1 is what Raspberry Pi's own repos ship for the AI HAT+ 2: everything comes through apt, and the Python binding is a Debian package, so no venv is needed. The gateway ran on it first. It worked, but with fewer models, and with the release bug that forced a full VDevice rebuild for every swap. HailoRT 5.4.0 replaced it (`Manual.md`, HailoRT 5.4.0 install). Nothing of 5.1.1 is kept on the Pi: going back to it installs it again from the repos.

## What 5.1.1 was

| Item | 5.1.1 |
| --- | --- |
| Packages | `h10-hailort` 5.1.1, `h10-hailort-pcie-driver` 5.1.1, `hailo-h10-all` 5.1.1 (metapackage), `python3-h10-hailort` 5.1.1-1, `hailo-tappas-core` 5.1.0, `python3-hailo-tappas` 5.1.0, `hailo-models` 1.0.0-2, `rpicam-apps-hailo-postprocess` |
| Device node | `/dev/hailo0` |
| Python | the system's, `/usr/bin/python3`; the binding already had the `LLM`, `VLM` and `Speech2Text` classes |
| Models | from `https://dev-public.hailo.ai/v5.1.1/blob/<Model>.hef`: Qwen2-VL-2B-Instruct, Qwen2.5-1.5B-Instruct, DeepSeek-R1-Distill-Qwen-1.5B, Qwen2.5-Coder-1.5B-Instruct and Whisper-Base; also offered, Qwen2-1.5B-Instruct and Llama3.2-3B-Instruct (2.7 tok/s, accuracy "under optimization") |
| The gateway's last setup | Qwen2-VL, DeepSeek and the Coder, with Qwen2-VL the default; Whisper-Base; audio cut at the quietest point between 6 and 10 s |

How it differed from 5.4.0, as the smoke tests of 2026-10-09 found:

- **A second generative model** failed with a bare `HAILO_INTERNAL_FAILURE`, where 5.4.0 says the KV cache is in use.
- **An LLM could not be created after a VLM was released**, so every swap tore down and rebuilt the whole VDevice, slot model first, then Whisper: 26 to 69 s a swap. The current `hailo_gw.py` tries the in-place swap first and falls back to that rebuild, so it runs on 5.1.1 too, at that cost.
- **Whisper had no language detection** and defaulted to `en`.
- **Whisper-Base's own segmentation dropped a sentence** of a 25 s clip, which is why the gateway cuts long audio at quiet points.

## Going back to 5.1.1

About 10 minutes, two reboots and the downloads, as root on the Pi. The key file and the settings stay; the steps change only what differs.

1. **Remove 5.4.0 wholly** first, as 5.1.1 was removed before 5.4.0 went in. Dry run, read every `Purg` and `Remv` line, then purge and reboot, so that the 5.4.0 driver is unloaded:

   ```bash
   systemctl stop hailo-gw
   apt-mark unhold hailort h10-hailort-pcie-driver
   apt purge --simulate hailort h10-hailort-pcie-driver
   apt purge hailort h10-hailort-pcie-driver
   apt autoremove --purge
   rm -rf /opt/hailort5.4.0_venv
   reboot
   ```

   Then each of these must print nothing:

   ```bash
   dpkg -l | grep -iE 'hailo|h10'
   lsmod | grep -i hailo
   dkms status | grep -i hailo
   python3 -c "import hailo_platform" 2>/dev/null && echo "hailo_platform is still importable"
   ```

   The 5.4.0 HEFs cannot run on 5.1.1. They can stay in `/opt/hailo-models-5.4.0` for a return to 5.4.0, or be deleted with `rm -rf /opt/hailo-models-5.4.0`.
2. **Install 5.1.1** from Raspberry Pi's repos, and check the firmware and the Python binding:

   ```bash
   apt update && apt full-upgrade -y && rpi-eeprom-update -a
   apt install dkms hailo-h10-all
   reboot
   hailortcli fw-control identify          # Firmware Version: 5.1.1, HAILO10H
   cd /tmp && runuser -u hailo -- python3 -c "import hailo_platform.genai as g; print([n for n in dir(g) if not n.startswith('_')])"
   # ['LLM', 'Speech2Text', 'Speech2TextTask', 'VDevice', 'VLM']
   ```
3. **The 5.1.1 models**, each in the folder of its kind, and the gateway's link pointed at them:

   ```bash
   install -d -m 0755 /opt/hailo-models-5.1.1/vlm /opt/hailo-models-5.1.1/llm /opt/hailo-models-5.1.1/stt
   cd /opt/hailo-models-5.1.1
   B=https://dev-public.hailo.ai/v5.1.1/blob
   wget -c -P vlm "$B/Qwen2-VL-2B-Instruct.hef"
   for m in Qwen2.5-1.5B-Instruct DeepSeek-R1-Distill-Qwen-1.5B Qwen2.5-Coder-1.5B-Instruct; do
     wget -c -P llm "$B/$m.hef"
   done
   wget -c -P stt "$B/Whisper-Base.hef"
   chmod 0644 */*.hef && ls -lhR
   ln -sfn /opt/hailo-models-5.1.1 /opt/hailo-gw/models
   ```

   The ids: `qwen2-vl-2b-instruct`; `qwen2.5-1.5b-instruct`, `deepseek-r1-distill-qwen-1.5b` and `qwen2.5-coder-1.5b-instruct`; and `whisper-base`. A client that names an id only 5.4.0 has, such as `qwen3-vl-2b-instruct` or `whisper-small`, needs one of these.
4. **The unit**: the system's Python, the 5.1.1 device node, and the 5.1.1 models' folder in place of the 5.4.0 one and the venv:

   ```bash
   sed -i -e 's|^ExecStart=/opt/hailort5.4.0_venv/bin/python |ExecStart=/usr/bin/python3 |' \
          -e 's|^DeviceAllow=/dev/h1x-0 rw$|DeviceAllow=/dev/hailo0 rw|' \
          -e 's|^ReadOnlyPaths=.*|ReadOnlyPaths=/opt/hailo-models-5.1.1 /opt/hailo-gw|' \
          /etc/systemd/system/hailo-gw.service
   grep -E '^(ExecStart|DeviceAllow|ReadOnlyPaths)=' /etc/systemd/system/hailo-gw.service
   ```
5. **The settings**: the 5.1.1 default model, and audio cut at the quietest point between 6 and 10 s, for Whisper-Base:

   ```bash
   sed -i -e 's|^HAILO_GW_DEFAULT_MODEL=.*|HAILO_GW_DEFAULT_MODEL=qwen2-vl-2b-instruct|' \
          -e 's|^HAILO_GW_STT_CHUNK_MIN_S=.*|HAILO_GW_STT_CHUNK_MIN_S=6|' \
          -e 's|^HAILO_GW_STT_CHUNK_MAX_S=.*|HAILO_GW_STT_CHUNK_MAX_S=10|' \
          /etc/hailo-gw/hailo-gw.env
   ```
6. **Start it and check it:**

   ```bash
   systemctl daemon-reload && systemctl restart hailo-gw
   journalctl -u hailo-gw -n 20 --no-pager      # ready: qwen2-vl-2b-instruct, whisper-base (available: ...)
   curl -s http://127.0.0.1:8090/healthz; echo
   ```

   The HTTP tests in `Manual.md`'s Operations apply, with a 5.1.1 id in the swap test. The smoke test, `smoke_test_54.py`, is written for 5.4.0 and its folder, and does not apply.

One community report says reinstalling 5.1.1 later failed in a post-install script; that was the zoo package, `hailo-gen-ai-model-zoo`, not the runtime.

## Sources

- [Hailo GenAI model zoo: models for v5.1.1](https://github.com/hailo-ai/hailo_model_zoo_genai/blob/v5.1.1/docs/MODELS.rst)
- `Manual.md`, for the Pi's base setup, the gateway, its unit and its operations.
