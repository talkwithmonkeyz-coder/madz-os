// Madz OS layout: floating centered dock at the bottom + slim top status bar.
var wp = "file:///usr/share/wallpapers/MadzOS/contents/images/3840x2160.png";
desktopsForActivity(currentActivity()).forEach(function (d) {
    d.wallpaperPlugin = "org.kde.image";
    d.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
    d.writeConfig("Image", wp);
});

// ---- top bar: launcher, global search, clock, system tray
var top = new Panel();
top.location = "top";
top.height = Math.round(gridUnit * 1.6);
top.floating = true;
top.addWidget("org.kde.plasma.kickoff").currentConfigGroup = ["General"];
top.addWidget("org.kde.plasma.appmenu");
top.addWidget("org.kde.plasma.panelspacer");
var clock = top.addWidget("org.kde.plasma.digitalclock");
clock.currentConfigGroup = ["Appearance"];
clock.writeConfig("showDate", "true");
clock.writeConfig("dateFormat", "isoDate");
top.addWidget("org.kde.plasma.panelspacer");
top.addWidget("org.kde.plasma.systemmonitor.cpu");
top.addWidget("org.kde.plasma.systemtray");

// ---- bottom dock
var dock = new Panel();
dock.location = "bottom";
dock.height = Math.round(gridUnit * 3.2);
dock.floating = true;
dock.lengthMode = "fit";
dock.alignment = "center";
dock.hiding = "dodgewindows";
var tasks = dock.addWidget("org.kde.plasma.icontasks");
tasks.currentConfigGroup = ["General"];
tasks.writeConfig("launchers", [
    "applications:madz-jarvis.desktop",
    "applications:madz-terminal.desktop",
    "applications:org.kde.dolphin.desktop",
    "applications:firefox-esr.desktop",
    "applications:org.kde.kate.desktop",
    "applications:org.kde.discover.desktop",
    "applications:systemsettings.desktop"
]);
