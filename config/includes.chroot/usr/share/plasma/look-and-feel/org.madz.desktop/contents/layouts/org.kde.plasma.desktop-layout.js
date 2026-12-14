// Madz OS layout: Windows 11 style. One full-width taskbar at the bottom with the
// Start button and pinned apps centered, system tray + clock on the right.
var wp = "file:///usr/share/wallpapers/MadzOS/contents/images/3840x2160.png";
desktopsForActivity(currentActivity()).forEach(function (d) {
    d.wallpaperPlugin = "org.kde.image";
    d.currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
    d.writeConfig("Image", wp);
});

var bar = new Panel();
bar.location = "bottom";
bar.height = Math.round(gridUnit * 2.6);
bar.floating = false;
bar.lengthMode = "fill";

bar.addWidget("org.kde.plasma.panelspacer");               // pushes the centre group to the middle

var start = bar.addWidget("org.kde.plasma.kickoff");        // Start menu
start.currentConfigGroup = ["General"];
start.writeConfig("icon", "madz-logo");
start.writeConfig("favoritesDisplay", "0");                 // grid of pinned apps, like Windows 11
start.writeConfig("applicationsDisplay", "1");
start.writeConfig("showActionButtonCaptions", "false");
start.writeConfig("favoritesPortedToKAstats", "false");      // import this pinned list on first login
start.writeConfig("favorites", [
    "firefox-esr.desktop", "org.kde.dolphin.desktop", "madz-terminal.desktop", "madz-jarvis.desktop",
    "libreoffice-writer.desktop", "libreoffice-calc.desktop", "libreoffice-impress.desktop",
    "thunderbird.desktop", "vlc.desktop", "org.kde.elisa.desktop", "gimp.desktop",
    "org.kde.kcalc.desktop", "org.kde.kclock.desktop", "org.kde.kweather.desktop",
    "org.kde.discover.desktop", "systemsettings.desktop", "org.kde.plasma-systemmonitor.desktop",
    "org.keepassxc.KeePassXC.desktop"
]);

var search = bar.addWidget("org.kde.milou");                 // search box next to Start
var tasks = bar.addWidget("org.kde.plasma.icontasks");       // pinned + running apps
tasks.currentConfigGroup = ["General"];
tasks.writeConfig("launchers", [
    "applications:org.kde.dolphin.desktop",
    "applications:firefox-esr.desktop",
    "applications:madz-terminal.desktop",
    "applications:madz-jarvis.desktop",
    "applications:libreoffice-writer.desktop",
    "applications:org.kde.discover.desktop",
    "applications:systemsettings.desktop"
]);
tasks.writeConfig("iconSpacing", "2");
tasks.writeConfig("indicateAudioStreams", "true");

bar.addWidget("org.kde.plasma.panelspacer");

bar.addWidget("org.kde.plasma.systemtray");
var clock = bar.addWidget("org.kde.plasma.digitalclock");   // time over date, like Windows
clock.currentConfigGroup = ["Appearance"];
clock.writeConfig("showDate", "true");
clock.writeConfig("dateDisplayFormat", "BelowTime");
clock.writeConfig("dateFormat", "shortDate");
bar.addWidget("org.kde.plasma.showdesktop");                 // corner "peek at desktop"
