"""Madz Easy - help and comfort for everyone (Meta+F1).

Two big tabs, plain words, English or Tamil at one tap:
  Help me   type what you want ("wifi", "print", "net varala", "தமிழ்") and get
            simple numbered steps plus a big "Do it for me" button.
  Comfort   large on/off switches: bigger text, bigger pointer, screen reader,
            magnifier, colour filters, sticky keys, on-screen keyboard, Tamil typing...
Nothing here needs a terminal. Backend: easy.py.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys

sys.path.insert(0, "/usr/lib/madz")
from PyQt6 import QtCore, QtGui, QtWidgets  # noqa: E402

import easy  # noqa: E402
import madz_style as S  # noqa: E402

P = S.palette()
T = S.TYPE
CSS = S.qss() + f"""
#side {{ background:{P['tile']}; border-right:1px solid {P['hairline']}; }}
QPushButton#nav {{ text-align:left; padding:14px 16px; font-size:{T['headline']}px; border-radius:12px;
                  background:transparent; border:1px solid transparent; }}
QPushButton#nav:hover {{ background:{P['tile_hover']}; }}
QPushButton#nav:checked {{ background:{P['accent_soft']}; border-color:{P['accent_line']}; }}
#hero {{ font-size:{T['title'] + 4}px; font-weight:800; letter-spacing:-0.4px; }}
#ask {{ font-size:{T['headline']}px; padding:14px 18px; border-radius:14px; }}
#taskTitle {{ font-size:{T['title']}px; font-weight:800; }}
#step {{ font-size:{T['headline']}px; line-height:150%; }}
#num {{ background:{P['accent']}; color:#FFFFFF; border-radius:15px; min-width:30px; max-width:30px;
        min-height:30px; max-height:30px; font-weight:800; qproperty-alignment:AlignCenter; }}
QPushButton#big {{ font-size:{T['headline']}px; padding:14px 26px; border-radius:14px; }}
QListWidget#tasks::item {{ padding:12px 14px; font-size:{T['body'] + 1}px; }}
#swTitle {{ font-size:{T['headline']}px; font-weight:700; }}
#swDesc {{ color:{P['text2']}; }}
#swIcon {{ font-size:{T['title'] + 4}px; min-width:44px; }}
#status {{ color:{P['success']}; font-weight:600; }}
#aiBox {{ font-size:{T['body'] + 1}px; }}
"""

UI = {
    "en": dict(help="Help me", comfort="Comfort", hero="What do you want to do?",
               ask="Type in your own words… e.g. connect wifi, print, no sound, தமிழ் type",
               doit="Do it for me", read="Read aloud", noresult="No ready answer for that yet.",
               askai="Ask Madz AI", all="All", lang="தமிழ்", comfort_hero="Make Madz comfortable for you",
               comfort_sub="Every switch works instantly. Turn it off again any time.",
               easy="Make everything easy", vision="I have low vision", hearing="I have trouble hearing",
               motor="I have trouble using the keyboard/mouse", reset="Back to normal",
               presets="One-tap setups", groups=dict(see="Seeing", hear="Hearing", type="Typing",
                                                     move="Mouse & clicking", calm="Calm"),
               thinking="Madz AI is thinking…", ai_off="Madz AI is not ready yet. Open Madz AI once to set it up.",
               relogin="Some apps pick this up after you log out and back in."),
    "ta": dict(help="உதவி", comfort="வசதி", hero="நீங்கள் என்ன செய்ய வேண்டும்?",
               ask="உங்கள் சொந்த வார்த்தைகளில் தட்டச்சு செய்யுங்கள்… எ.கா. wifi, print, ஒலி இல்லை",
               doit="எனக்காகச் செய்", read="சத்தமாக வாசி", noresult="இதற்கு இன்னும் தயாரான பதில் இல்லை.",
               askai="Madz AI-யிடம் கேள்", all="அனைத்தும்", lang="English",
               comfort_hero="Madz-ஐ உங்களுக்கு வசதியாக்குங்கள்",
               comfort_sub="ஒவ்வொரு சுவிட்சும் உடனே வேலை செய்யும். எப்போது வேண்டுமானாலும் அணைக்கலாம்.",
               easy="எல்லாவற்றையும் எளிதாக்கு", vision="எனக்கு பார்வை குறைவு", hearing="எனக்கு காது கேட்பதில் சிரமம்",
               motor="விசைப்பலகை/மவுஸ் பயன்படுத்த சிரமம்", reset="இயல்பு நிலைக்கு",
               presets="ஒரே தட்டில் அமைப்பு", groups=dict(see="பார்வை", hear="கேட்டல்", type="தட்டச்சு",
                                                     move="மவுஸ் & கிளிக்", calm="அமைதி"),
               thinking="Madz AI யோசிக்கிறது…", ai_off="Madz AI இன்னும் தயாராகவில்லை. ஒருமுறை Madz AI-ஐத் திறந்து அமைக்கவும்.",
               relogin="சில செயலிகள் வெளியேறி மீண்டும் நுழைந்த பின் இதைப் பின்பற்றும்."),
}


def default_lang() -> str:
    v = easy.madz_get("language", "")
    if v in UI:
        return v
    return "ta" if os.environ.get("LANG", "").startswith("ta") else "en"


def say(text: str) -> None:
    subprocess.run(["pkill", "-f", "madz-say"], check=False)
    if shutil.which("madz-say"):
        subprocess.Popen(["madz-say", text], start_new_session=True)


class Toggle(QtWidgets.QAbstractButton):
    """Big, obvious on/off switch (52x30) with a sliding knob; keyboard + screen-reader friendly."""

    def __init__(self):
        super().__init__()
        self.setCheckable(True)
        self.setFixedSize(56, 32)
        self.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(QtCore.Qt.FocusPolicy.StrongFocus)
        self._pos = 0.0
        self.anim = QtCore.QVariantAnimation(self, duration=140)
        self.anim.valueChanged.connect(self._set_pos)
        self.toggled.connect(self._animate)

    def _set_pos(self, v):
        self._pos = float(v); self.update()

    def _animate(self, on):
        self.anim.stop(); self.anim.setStartValue(self._pos); self.anim.setEndValue(1.0 if on else 0.0)
        self.anim.start()

    def sync(self, on: bool):
        self.blockSignals(True); self.setChecked(on); self.blockSignals(False)
        self._pos = 1.0 if on else 0.0; self.update()

    def sizeHint(self):
        return QtCore.QSize(56, 32)

    def paintEvent(self, _e):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        off, on = QtGui.QColor(P["text3"]), QtGui.QColor(P["accent"])
        c = QtGui.QColor(int(off.red() + (on.red() - off.red()) * self._pos),
                         int(off.green() + (on.green() - off.green()) * self._pos),
                         int(off.blue() + (on.blue() - off.blue()) * self._pos),
                         255)
        p.setPen(QtGui.QPen(QtGui.QColor(P["accent"] if self.hasFocus() else P["border"]), 1.5))
        p.setBrush(c)
        p.drawRoundedRect(QtCore.QRectF(1, 1, 54, 30), 15, 15)
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor("#FFFFFF"))
        p.drawEllipse(QtCore.QPointF(16 + 24 * self._pos, 16), 12, 12)


class AIWorker(QtCore.QThread):
    done = QtCore.pyqtSignal(str)

    def __init__(self, question: str, lang: str):
        super().__init__()
        self.q, self.lang = question, lang

    def run(self):
        try:
            import madz_ai as ai
            sysmsg = ("You are the friendly help desk of Madz OS (Debian 13, KDE Plasma 6). The user may be a "
                      "beginner. Answer in 3-5 very short numbered steps using the names they see on screen "
                      "(Dock, Madz button, Meta + A Control Center, Madz Store, Madz Files, System Settings). "
                      "No terminal commands unless they ask. Reply in the user's language "
                      + ("(Tamil script)." if self.lang == "ta" else "(English, or Tanglish if they wrote Tanglish)."))
            out = ai.chat([{"role": "system", "content": sysmsg}, {"role": "user", "content": self.q}], purpose="fast")
            self.done.emit(ai.strip_thinking(out).strip() or "…")
        except Exception:
            self.done.emit("")


class Easy(QtWidgets.QWidget):
    def __init__(self, start: str = "help", query: str = ""):
        super().__init__()
        self.setObjectName("window")
        self.setStyleSheet(CSS)
        self.setWindowTitle("Madz Easy")
        self.lang = default_lang()
        try:
            self.data = easy.load_help()
        except Exception:
            self.data = {"categories": [], "tasks": []}
        self.cat = None
        self.current = None
        self.ai = None

        root = QtWidgets.QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- sidebar
        side = QtWidgets.QFrame(); side.setObjectName("side"); side.setMaximumWidth(int(230 * S.text_scale()))
        sl = QtWidgets.QVBoxLayout(side); sl.setContentsMargins(14, 20, 14, 16); sl.setSpacing(6)
        brand = QtWidgets.QLabel("Madz Easy"); brand.setObjectName("title"); sl.addWidget(brand)
        sl.addSpacing(12)
        self.nav_help = self._nav("🙋", self.show_help)
        self.nav_comfort = self._nav("♿", self.show_comfort)
        sl.addWidget(self.nav_help); sl.addWidget(self.nav_comfort)
        sl.addStretch(1)
        self.lang_btn = QtWidgets.QPushButton(); self.lang_btn.setObjectName("chip")
        self.lang_btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.lang_btn.clicked.connect(self.toggle_lang)
        sl.addWidget(self.lang_btn)
        hint = QtWidgets.QLabel("Meta + F1"); hint.setObjectName("hint"); sl.addWidget(hint)
        root.addWidget(side)

        self.stack = QtWidgets.QStackedWidget()
        root.addWidget(self.stack, 1)
        self.stack.addWidget(self._help_page())
        self.stack.addWidget(self._comfort_page())

        self.retext()
        if query:
            self.search.setText(query)
        (self.show_comfort if start == "comfort" else self.show_help)()
        S.fit(self, 1080, 720)

    # ------------------------------------------------------------ helpers
    def _nav(self, icon, slot):
        b = QtWidgets.QPushButton(); b.setObjectName("nav"); b.setCheckable(True)
        b.setProperty("icon_txt", icon)
        b.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(slot)
        return b

    def t(self, key):
        return UI[self.lang][key]

    def L(self, obj, key):  # bilingual field from help json / switch
        if self.lang == "ta":
            return obj.get(key + "_ta") or obj.get(key, "")
        return obj.get(key, "")

    # ------------------------------------------------------------ help page
    def _help_page(self):
        w = QtWidgets.QWidget()
        v = QtWidgets.QVBoxLayout(w); v.setContentsMargins(30, 26, 30, 24); v.setSpacing(14)
        self.hero = QtWidgets.QLabel(); self.hero.setObjectName("hero"); v.addWidget(self.hero)
        self.search = QtWidgets.QLineEdit(); self.search.setObjectName("ask"); self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.refresh_tasks)
        self.search.returnPressed.connect(self._enter)
        v.addWidget(self.search)

        self.chips = S.flow_layout(8)   # wraps to a 2nd line on narrow windows instead of overflowing
        self.chip_group = QtWidgets.QButtonGroup(self); self.chip_group.setExclusive(True)
        v.addLayout(self.chips)

        body = QtWidgets.QHBoxLayout(); body.setSpacing(16)
        self.tasks = S.tidy_list(QtWidgets.QListWidget(), wrap=True); self.tasks.setObjectName("tasks"); self.tasks.setMinimumWidth(190); self.tasks.setMaximumWidth(340)   # 190: leaves room for the button row on 1024x600 netbooks
        self.tasks.currentItemChanged.connect(lambda cur, _p: self.open_task(cur.data(256) if cur else None))
        body.addWidget(self.tasks)

        detail = QtWidgets.QFrame(); detail.setObjectName("tile")
        dl = QtWidgets.QVBoxLayout(detail); dl.setContentsMargins(26, 22, 26, 22); dl.setSpacing(14)
        self.d_title = QtWidgets.QLabel(); self.d_title.setObjectName("taskTitle"); self.d_title.setWordWrap(True)
        dl.addWidget(self.d_title)
        steps_w = QtWidgets.QWidget()
        sv = QtWidgets.QVBoxLayout(steps_w); sv.setContentsMargins(0, 0, 0, 0); sv.setSpacing(0)
        self.steps_box = QtWidgets.QVBoxLayout(); self.steps_box.setSpacing(12); sv.addLayout(self.steps_box)
        sv.addStretch(1)
        dl.addWidget(S.scrollable(steps_w), 1)   # long steps / Biggest text scroll, never overlap
        self.ai_box = QtWidgets.QLabel(); self.ai_box.setObjectName("aiBox"); self.ai_box.setWordWrap(True)
        self.ai_box.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        self.ai_box.hide(); dl.addWidget(self.ai_box)
        self.status = QtWidgets.QLabel(); self.status.setObjectName("status"); self.status.setWordWrap(True)
        dl.addWidget(self.status)
        row = QtWidgets.QHBoxLayout(); row.setSpacing(10)
        self.do_btn = QtWidgets.QPushButton(); self.do_btn.setObjectName("primary")
        self.do_btn.setProperty("class", "big"); self.do_btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self.do_btn.setMinimumHeight(50)
        self.do_btn.clicked.connect(self.do_it)
        self.read_btn = QtWidgets.QPushButton(); self.read_btn.setMinimumHeight(50)
        self.read_btn.clicked.connect(self.read_task)
        self.ai_btn = QtWidgets.QPushButton(); self.ai_btn.setMinimumHeight(50)
        self.ai_btn.clicked.connect(self.ask_ai)
        row.addWidget(self.do_btn); row.addWidget(self.read_btn); row.addStretch(1); row.addWidget(self.ai_btn)
        dl.addLayout(row)
        body.addWidget(detail, 1)
        v.addLayout(body, 1)
        return w

    def build_chips(self):
        while self.chips.count():
            it = self.chips.takeAt(0)
            if it.widget():
                cw = it.widget()
                self.chip_group.removeButton(cw)
                cw.hide(); cw.setParent(None); cw.deleteLater()
        for cid, label in [(None, self.t("all"))] + [(c["id"], f"{c.get('icon', '')} {self.L(c, 'title')}".replace("&", "&&"))
                                                     for c in self.data["categories"]]:
            b = QtWidgets.QPushButton(label); b.setObjectName("chip"); b.setCheckable(True)
            b.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            b.setChecked(cid == self.cat)
            b.clicked.connect(lambda _c, c=cid: self.set_cat(c))
            self.chip_group.addButton(b); self.chips.addWidget(b)

    def set_cat(self, cid):
        self.cat = cid
        self.refresh_tasks()

    def refresh_tasks(self):
        q = self.search.text().strip()
        if q:
            items = easy.search(q, self.data, limit=12)
        else:
            items = [t for t in self.data["tasks"] if self.cat in (None, t["category"])]
        self.tasks.blockSignals(True)
        self.tasks.clear()
        for t in items:
            it = QtWidgets.QListWidgetItem(self.L(t, "title"))
            it.setData(256, t)
            self.tasks.addItem(it)
        self.tasks.blockSignals(False)
        if items:
            self.tasks.setCurrentRow(0)
            self.open_task(items[0])
        else:
            self.open_task(None, no_match=q)

    def _enter(self):
        if self.tasks.count() == 0:
            self.ask_ai()
        elif self.current:
            self.do_it()

    def _clear_steps(self):
        while self.steps_box.count():
            it = self.steps_box.takeAt(0)
            lay = it.layout()
            if lay:
                while lay.count():
                    x = lay.takeAt(0)
                    xw = x.widget()
                    if xw:   # detach now: a deleteLater()'d label stays painted until the next loop
                        xw.hide(); xw.setParent(None); xw.deleteLater()
                lay.setParent(None)
            elif it.widget():
                iw = it.widget(); iw.hide(); iw.setParent(None); iw.deleteLater()

    def open_task(self, task, no_match: str = ""):
        self.current = task
        self._clear_steps()
        self.status.clear(); self.ai_box.hide()
        if not task:
            self.d_title.setText(self.t("noresult") if no_match else "")
            self.do_btn.hide(); self.read_btn.hide()
            self.ai_btn.setVisible(bool(no_match))
            return
        self.d_title.setText(self.L(task, "title"))
        steps = task.get("steps_ta") if self.lang == "ta" and task.get("steps_ta") else task.get("steps", [])
        for i, s in enumerate(steps, 1):
            r = QtWidgets.QHBoxLayout(); r.setSpacing(14)
            n = QtWidgets.QLabel(str(i)); n.setObjectName("num")
            lab = QtWidgets.QLabel(s); lab.setObjectName("step"); lab.setWordWrap(True)
            r.addWidget(n, 0, QtCore.Qt.AlignmentFlag.AlignTop); r.addWidget(lab, 1)
            self.steps_box.addLayout(r)
        act = task.get("action") or {}
        self.do_btn.setVisible(bool(act))
        self.do_btn.setText("✨  " + (self.L(act, "label") or self.t("doit")))
        self.read_btn.show(); self.ai_btn.show()

    def do_it(self):
        if not self.current:
            return
        try:
            msg = easy.do_task(self.current)
        except Exception as e:  # never crash on a help click
            msg = f"⚠ {e}"
        self.status.setText("✓ " + msg if msg else "")
        self.refresh_switches()

    def read_task(self):
        if not self.current:
            return
        steps = self.current.get("steps_ta") if self.lang == "ta" and self.current.get("steps_ta") \
            else self.current.get("steps", [])
        say(self.L(self.current, "title") + ". " + " ".join(steps))

    def ask_ai(self):
        q = self.search.text().strip() or (self.L(self.current, "title") if self.current else "")
        if not q:
            return
        self.ai_box.setText(self.t("thinking")); self.ai_box.show()
        self.ai = AIWorker(q, self.lang)
        self.ai.done.connect(lambda txt: self.ai_box.setText(txt or self.t("ai_off")))
        self.ai.start()

    # ------------------------------------------------------------ comfort page
    def _comfort_page(self):
        scroll = QtWidgets.QScrollArea(); scroll.setWidgetResizable(True)
        w = QtWidgets.QWidget(); scroll.setWidget(w)
        v = QtWidgets.QVBoxLayout(w); v.setContentsMargins(30, 26, 30, 30); v.setSpacing(12)
        self.c_hero = QtWidgets.QLabel(); self.c_hero.setObjectName("hero"); v.addWidget(self.c_hero)
        self.c_sub = QtWidgets.QLabel(); self.c_sub.setObjectName("subtitle"); v.addWidget(self.c_sub)

        self.preset_h = QtWidgets.QLabel(); self.preset_h.setObjectName("h"); v.addWidget(self.preset_h)
        pr = QtWidgets.QGridLayout(); pr.setSpacing(10)
        self.preset_btns = {}
        for i, (name, icon) in enumerate((("easy", "✨"), ("vision", "👁️"), ("hearing", "👂"),
                                          ("motor", "✋"), ("reset", "↺"))):
            b = QtWidgets.QPushButton(); b.setMinimumHeight(52)
            b.setObjectName("primary" if name == "easy" else "")
            b.setProperty("icon_txt", icon)
            b.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c, n=name: self.preset(n))
            self.preset_btns[name] = b
            pr.addWidget(b, i // 3, i % 3)
        v.addLayout(pr)
        self.c_status = QtWidgets.QLabel(); self.c_status.setObjectName("status"); self.c_status.setWordWrap(True)
        v.addWidget(self.c_status)

        self.toggles = {}
        self.sw_labels = {}
        self.group_heads = {}
        for g in ("see", "hear", "type", "move", "calm"):
            h = QtWidgets.QLabel(); h.setObjectName("h"); v.addSpacing(6); v.addWidget(h)
            self.group_heads[g] = h
            for sw in [s for s in easy.SWITCHES if s.group == g]:
                tile = QtWidgets.QFrame(); tile.setObjectName("tile")
                tl = QtWidgets.QHBoxLayout(tile); tl.setContentsMargins(16, 12, 16, 12); tl.setSpacing(14)
                ic = QtWidgets.QLabel(sw.icon); ic.setObjectName("swIcon")
                ic.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
                txt = QtWidgets.QVBoxLayout(); txt.setSpacing(2)
                ti = QtWidgets.QLabel(); ti.setObjectName("swTitle")
                de = QtWidgets.QLabel(); de.setObjectName("swDesc"); de.setWordWrap(True)
                txt.addWidget(ti); txt.addWidget(de)
                cb = Toggle()
                cb.setAccessibleName(sw.title)
                cb.toggled.connect(lambda on, sid=sw.id: self.flip(sid, on))
                tl.addWidget(ic); tl.addLayout(txt, 1); tl.addWidget(cb)
                if sw.id == "color_filter":
                    self.filter_mode = QtWidgets.QComboBox()
                    self.filter_mode.addItems(["Red-green (deuteranopia)", "Red-green (protanopia)", "Blue-yellow (tritanopia)"])
                    self.filter_mode.currentIndexChanged.connect(lambda _i: self.flip("color_filter", True)
                                                                 if self.toggles["color_filter"].isChecked() else None)
                    tl.insertWidget(2, self.filter_mode)
                v.addWidget(tile)
                self.toggles[sw.id] = cb
                self.sw_labels[sw.id] = (ti, de, sw)
        v.addStretch(1)
        self.refresh_switches()
        return scroll

    def refresh_switches(self):
        for sid, cb in getattr(self, "toggles", {}).items():
            try:
                on = easy.is_on(sid)
            except Exception:
                on = False
            cb.sync(on)

    def flip(self, sid, on):
        mode = "deuteranopia"
        if sid == "color_filter":
            mode = ("deuteranopia", "protanopia", "tritanopia")[self.filter_mode.currentIndex()]
        if sid in ("big_text", "huge_text") and on:  # the two text sizes are one choice
            other = "huge_text" if sid == "big_text" else "big_text"
            self.toggles[other].sync(False)
        if sid in ("osk", "tamil_typing") and on:   # one input method at a time
            other = "tamil_typing" if sid == "osk" else "osk"
            self.toggles[other].sync(False)
        try:
            msg = easy.set_switch(sid, on, mode=mode)
        except Exception as e:
            msg = f"⚠ {e}"
        if sid in ("big_text", "huge_text", "big_cursor", "high_contrast"):
            msg += "  " + self.t("relogin")
        self.c_status.setText("✓ " + msg)

    def preset(self, name):
        try:
            easy.apply_preset(name)
            self.c_status.setText("✓ " + self.preset_btns[name].text().split("  ", 1)[-1] + " — " + self.t("relogin"))
        except Exception as e:
            self.c_status.setText(f"⚠ {e}")
        self.refresh_switches()

    # ------------------------------------------------------------ nav + language
    def show_help(self):
        self.stack.setCurrentIndex(0); self.nav_help.setChecked(True); self.nav_comfort.setChecked(False)
        self.search.setFocus()

    def show_comfort(self):
        self.stack.setCurrentIndex(1); self.nav_comfort.setChecked(True); self.nav_help.setChecked(False)
        self.refresh_switches()

    def toggle_lang(self):
        self.lang = "ta" if self.lang == "en" else "en"
        easy.madz_set("language", self.lang)
        self.retext()

    def retext(self):
        self.nav_help.setText(f"{self.nav_help.property('icon_txt')}   {self.t('help')}")
        self.nav_comfort.setText(f"{self.nav_comfort.property('icon_txt')}   {self.t('comfort')}")
        self.lang_btn.setText("🌐  " + self.t("lang"))
        self.hero.setText(self.t("hero"))
        self.search.setPlaceholderText(self.t("ask"))
        self.read_btn.setText("🔊  " + self.t("read"))
        self.ai_btn.setText("✨  " + self.t("askai"))
        self.c_hero.setText(self.t("comfort_hero")); self.c_sub.setText(self.t("comfort_sub"))
        self.preset_h.setText(self.t("presets").upper())
        for name, b in self.preset_btns.items():
            b.setText(f"{b.property('icon_txt')}  {self.t(name)}")
        for g, h in self.group_heads.items():
            h.setText(self.t("groups")[g].upper())
        for sid, (ti, de, sw) in self.sw_labels.items():
            ti.setText(sw.title_ta if self.lang == "ta" else sw.title)
            de.setText(sw.desc_ta if self.lang == "ta" else sw.desc)
        self.build_chips()
        cur = self.current
        self.refresh_tasks()
        if cur and not self.search.text():
            for i in range(self.tasks.count()):
                if self.tasks.item(i).data(256)["id"] == cur["id"]:
                    self.tasks.setCurrentRow(i)

    def keyPressEvent(self, e):
        if e.key() == QtCore.Qt.Key.Key_Escape:
            if self.search.text():
                self.search.clear()
            else:
                self.close()
        else:
            super().keyPressEvent(e)


def run(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    start = "comfort" if "--comfort" in argv else "help"
    query = ""
    if "--search" in argv:
        i = argv.index("--search")
        query = " ".join(argv[i + 1:])
    S.own_look()
    app = QtWidgets.QApplication(sys.argv[:1])
    app.setApplicationName("Madz Easy")
    app.setDesktopFileName("madz-easy")
    app.setWindowIcon(QtGui.QIcon(S.icon_path("madz-easy")))
    S.polish(app)
    w = Easy(start, query)
    w.show(); w.activateWindow(); w.raise_()
    return app.exec()
