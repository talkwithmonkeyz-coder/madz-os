// Madz OS: Firefox ESR ignores the GTK-native titlebar-buttons pref and keeps
// drawing its own flat x - o icons in the tab strip. Let KWin draw the window
// title bar instead, so Firefox gets the same WhiteSur traffic lights as every
// other window.
pref("browser.tabs.inTitlebar", 0);
pref("widget.gtk.non-native-titlebar-buttons.enabled", false);
