var panel = new Panel;
panel.location = "bottom";
panel.height = 2 * Math.ceil(gridUnit * 2.4 / 2);
var menu = panel.addWidget("org.kde.plasma.kickoff");
menu.currentConfigGroup = ["General"];
menu.writeConfig("icon", "mavos");
menu.currentConfigGroup = ["Shortcuts"];
menu.writeConfig("global", "Alt+F1");
var tasks = panel.addWidget("org.kde.plasma.icontasks");
tasks.currentConfigGroup = ["General"];
var launchers = ["applications:mavos-center.desktop", "applications:org.kde.konsole.desktop", "applications:org.kde.dolphin.desktop", "applications:firefox-esr.desktop"];
// L'installateur disparaît du système installé : sans ce test, il y laisserait une icône vide
if (applicationExists("mavos-install.desktop")) {
    launchers.push("applications:mavos-install.desktop");
}
tasks.writeConfig("launchers", launchers);
panel.addWidget("org.kde.plasma.marginsseparator");
panel.addWidget("org.kde.plasma.systemtray");
panel.addWidget("org.kde.plasma.digitalclock");
var all = desktops();
for (var i = 0; i < all.length; i++) {
    all[i].wallpaperPlugin = "org.kde.image";
    all[i].currentConfigGroup = ["Wallpaper", "org.kde.image", "General"];
    all[i].writeConfig("Image", "file:///usr/share/wallpapers/MavOS/");
}
