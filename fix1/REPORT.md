## fix1

- window detector: True
- apps that opened: 143/152
- madz tools with errors: 1/36

### Apps that did not open

| app | why | output |
|---|---|---|
| madz-clip.desktop | no window in 25 s (still running) |  |
| madz-control.desktop | exited 0 without a window |  |
| madz-gaming-toggle.desktop | exited 0 without a window | Gaming Mode ON |
| madz-read.desktop | exited 0 without a window |  |
| madz-remote.desktop | exited 0 without a window | libEGL warning: egl: failed to create dri2 screen ⏎ libEGL warning: egl: failed to create dri2 screen ⏎ QLayout: Cannot add a null widget to QHBoxLayout/ ⏎ QThreadStorage: Thread 0x55ad24d78700 exited after QThreadStorage 9 destroyed |
| madz-timemachine.desktop | exited 0 without a window | libEGL warning: egl: failed to create dri2 screen ⏎ libEGL warning: egl: failed to create dri2 screen ⏎ QLayout: Cannot add a null widget to QHBoxLayout/ ⏎ QThreadStorage: Thread 0x556f75724700 exited after QThreadStorage 9 destroyed |
| madz-voice.desktop | crashed (exit 1) | d_config_evaluate) function snd_func_refer returned error: No such file or directory ⏎ ALSA lib conf.c:5728:(snd_config_expand) Evaluate error: No such file or directory ⏎ ALSA lib pcm.c:2722:(snd_pcm_open_noupdate) Unknown PCM default ⏎ arecord: main:850: audio open error: No such file or directory |
| madz-widgets.desktop | exited 0 without a window |  |
| org.fcitx.Fcitx5.desktop | no window in 25 s (still running) | panel new owner:  ⏎ I2026-12-17 21:36:32.561188 virtualkeyboard.cpp:218] VirtualKeyboard new owner:  ⏎ I2026-12-17 21:36:32.561285 portalsettingmonitor.cpp:97] A new portal show up, start a new query. ⏎ I2026-12-17 21:36:32.567423 portalsettingmonitor.cpp:97] A new portal show up, start a new query. |

### Slowest to open

- libreoffice-calc.desktop: 16.4 s
- audacity.desktop: 11.4 s
- firefox-esr.desktop: 8.3 s
- thunderbird.desktop: 8.1 s
- madz-vision.desktop: 7.1 s
- org.wireshark.Wireshark.desktop: 7.1 s
- org.kde.discover.desktop: 6.2 s
- konqbrowser.desktop: 5.3 s
- org.kde.kdenlive.desktop: 5.1 s
- org.kde.spectacle.desktop: 5.0 s
- com.obsproject.Studio.desktop: 4.1 s
- org.kde.khelpcenter.desktop: 4.1 s
- madz-box.desktop: 3.2 s
- libreoffice-draw.desktop: 3.1 s
- libreoffice-writer.desktop: 3.1 s

### Tools

| tool | rc | output |
|---|---|---|
| madz-ctf | 125 | [38;5;221mPulling + starting --help (first run downloads the image)...[0m ⏎ Error: must provide a non-empty container port to publish |
| madz-theme | 1 | unknown colour |
| madz-voice | 1 | d_config_evaluate) function snd_func_refer returned error: No such file or directory ⏎ ALSA lib conf.c:5728:(snd_config_expand) Evaluate error: No such file or directory ⏎ ALSA lib pcm.c:2722:(snd_pcm_open_noupdate) Unknown PCM default ⏎ arecord: main:850: audio open error: No such file or directory |

### Madz AI

**ollama_bin**
```
/usr/local/bin/ollama
ollama version is 0.40.23
```
**ollama_service**
```
active
     Active: active (running) since Thu 2026-12-17 21:07:26 UTC; 42min ago
 Invocation: fb43f253541d4ebea72540169c0e9ff6
   Main PID: 1364 (ollama)
      Tasks: 9 (limit: 4537)
     Memory: 397.5M (peak: 771M, swap: 3.4M, swap peak: 5.3M)
        CPU: 39.877s
     CGroup: /system.slice/ollama.service
             └─1364 /usr/local/bin/ollama serve
```
**tags**
```
{"models":[{"name":"qwen2.5:1.5b","model":"qwen2.5:1.5b","modified_at":"2026-12-17T20:30:29Z","size":986061892,"digest":"65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b","details":{"parent_model":"","format":"gguf","family":"qwen2","families":["qwen2"],"parameter_size":"1.5B","quantization_level":"Q4_K_M","context_length":32768,"embedding_length":1536,"runner":"ggml"},"capabilities":["completion","tools"]}]}
```
**madz_status**
```
ollama: up  models: qwen2.5:1.5b
nvidia key: not set
vision: qwen3-vl:4b-instruct (cloud off)
active: ollama · qwen2.5:1.5b
```
**jarvis_reply**
```
[38;5;201mMadz AI ❯ [0mHello, how can I help?
```
**jarvis_s**
```
53.3
```
**nexus_plan**
```
"name": "firefox"
      },
      "say": "Open Firefox",
      "risk": "safe",
      "why": "",
      "status": "pending",
      "result": ""
    },
    {
      "tool": "volume",
      "args": {
        "level": "40"
      },
      "say": "Volume 40%",
      "risk": "safe",
      "why": "",
      "status": "pending",
      "result": ""
    }
  ],
  "reply": "",
  "source": "rules",
  "lang": "en",
  "more": false
}
```
**nexus_s**
```
0.5
```
**nexus_ai_plan**
```
"tool": "system.status",
      "args": {},
      "say": "System status",
      "risk": "safe",
      "why": "",
      "status": "pending",
      "result": ""
    },
    {
      "tool": "app.open",
      "args": {
        "name": "biggest folder in home"
      },
      "say": "Open Biggest Folder In Home",
      "risk": "safe",
      "why": "",
      "status": "pending",
      "result": ""
    }
  ],
  "reply": "",
  "source": "rules",
  "lang": "en",
  "more": false
}
```
**nexus_ai_s**
```
0.1
```

### system_before

**failed_system**
```

```
**failed_user**
```
app-calamares\x2ddesktop\x2dicon@autostart.service loaded failed failed Add Calamares Desktop Icon
```
**idle_cpu_top**
```
{"name": "kwin_wayland", "cpu_pct": 9.4}
{"name": "madz-widgets", "cpu_pct": 0.5}
{"name": "pipewire-pulse", "cpu_pct": 0.3}
{"name": "pipewire", "cpu_pct": 0.2}
{"name": "fail2ban-server", "cpu_pct": 0.1}
{"name": "org_kde_powerde", "cpu_pct": 0.1}
{"name": "madz-wake", "cpu_pct": 0.1}
{"name": "rcu_preempt", "cpu_pct": 0.1}
{"name": "kworker/0:2-mm_percpu_wq", "cpu_pct": 0.1}
{"name": "kworker/1:3-mm_percpu_wq", "cpu_pct": 0.1}
{"name": "Xwayland", "cpu_pct": 0.1}
{"name": "parec", "cpu_pct": 0.1}
{"name": "systemd", "cpu_pct": 0.0}
{"name": "kthreadd", "cpu_pct": 0.0}
{"name": "pool_workqueue_release", "cpu_pct": 0.0}
```
**mem**
```
total        used        free      shared  buff/cache   available
Mem:            3921        2051         991         113        1318        1869
Swap:           3921           0        3921
```
**screens**
```
Output: 1 Virtual-1
	enabled
	connected
	priority 1
	Unknown
	Modes:  1:1280x800@75*!  2:5120x2160@50  3:4096x2160@50  4:3840x2160@60  5:3840x2160@60  6:3840x2160@50  7:1920x1440@60  8:2560x1080@50  9:1856x1392@60  10:1792x1344@60  11:2048x1152@60  12:1920x1200@60  13:1920x1080@60  14:1920x1080@50  15:1600x1200@60  16:1680x1050@60  17:1400x1050@60  18:1280x1024@60  19:1440x900@60  20:1280x960@60  21:1360x768@60  22:1280x768@60  23:1024x768@60  24:800x600@60  25:640x480@60  26:640x480@60 
	Geometry: 0,0 1280x800
	Scale: 1
	Rotation: 1
	Overscan: 0
	Vrr: incapable
	RgbRange: unknown
	HDR: incapable
	Wide Color Gamut: incapable
	ICC profile: none
	Color profile source: sRGB
	Color power preference: prefer efficiency and performance
	Brightness control: supported, set to 100% and dimming to 100%
```
**kdeglobals_dpi**
```
Scale=1
```
**coredumps**
```

```
**user_errors**
```

```
**errors**
```

```

### system_after

**failed_system**
```

```
**failed_user**
```
app-calamares\x2ddesktop\x2dicon@autostart.service loaded failed failed Add Calamares Desktop Icon
drkonqi-coredump-pickup.service                    loaded failed failed Consume pending crashes using DrKonqi
```
**idle_cpu_top**
```
{"name": "firefox-esr", "cpu_pct": 32.6}
{"name": "Isolated Web Co", "cpu_pct": 10.6}
{"name": "kswapd0", "cpu_pct": 3.1}
{"name": "kworker/u8:7-loop0", "cpu_pct": 1.7}
{"name": "kworker/u8:2-kvfree_rcu_reclaim", "cpu_pct": 1.6}
{"name": "madz-app", "cpu_pct": 1.3}
{"name": "pipewire", "cpu_pct": 1.0}
{"name": "pipewire-pulse", "cpu_pct": 0.8}
{"name": "kscreenlocker_g", "cpu_pct": 0.7}
{"name": "rcu_preempt", "cpu_pct": 0.6}
{"name": "kworker/0:0-events", "cpu_pct": 0.5}
{"name": "kworker/1:1-events", "cpu_pct": 0.5}
{"name": "kworker/0:1H-kblockd", "cpu_pct": 0.3}
{"name": "WebExtensions", "cpu_pct": 0.3}
{"name": "ksoftirqd/0", "cpu_pct": 0.2}
```
**mem**
```
total        used        free      shared  buff/cache   available
Mem:            3921        3563         149          59         630         358
Swap:           3921        3920           1
```
**screens**
```
Output: 1 Virtual-1
	enabled
	connected
	priority 1
	Unknown
	Modes:  1:1280x800@75*!  2:5120x2160@50  3:4096x2160@50  4:3840x2160@60  5:3840x2160@60  6:3840x2160@50  7:1920x1440@60  8:2560x1080@50  9:1856x1392@60  10:1792x1344@60  11:2048x1152@60  12:1920x1200@60  13:1920x1080@60  14:1920x1080@50  15:1600x1200@60  16:1680x1050@60  17:1400x1050@60  18:1280x1024@60  19:1440x900@60  20:1280x960@60  21:1360x768@60  22:1280x768@60  23:1024x768@60  24:800x600@60  25:640x480@60  26:640x480@60 
	Geometry: 0,0 1280x800
	Scale: 1
	Rotation: 1
	Overscan: 0
	Vrr: incapable
	RgbRange: unknown
	HDR: incapable
	Wide Color Gamut: incapable
	ICC profile: none
	Color profile source: sRGB
	Color power preference: prefer efficiency and performance
	Brightness control: supported, set to 100% and dimming to 30%
```
**kdeglobals_dpi**
```
Scale=1
```
**coredumps**
```

```
**user_errors**
```

```
**errors**
```

```

