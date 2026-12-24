// Rend les PNG à partir des SVG : node branding/render.js (Playwright requis)
const { chromium } = require('playwright'), fs = require('fs'), path = require('path');
const R = path.join(__dirname, '..'), D = R + '/packages/mavos-desktop/root/usr/share', I = R + '/packages/mavos-installer/root/etc/calamares/branding/mavos';
const jobs = [['wallpaper/mavos.svg', 1920, 1080, [D + '/wallpapers/MavOS/contents/images/1920x1080.png', D + '/sddm/themes/mavos/background.png', R + '/branding/splash/grub.png']],
  ['logo/mavos.svg', 256, 256, [D + '/plasma/look-and-feel/org.mavos.desktop/contents/splash/logo.png', D + '/sddm/themes/mavos/logo.png', I + '/logo.png']],
  ['logo/mavos.svg', 160, 160, [D + '/plymouth/themes/mavos/logo.png']]];
(async () => {
  const b = await chromium.launch();
  const shot = async (html, w, h, outs) => {
    const p = await b.newPage({ viewport: { width: w, height: h } });
    await p.setContent(`<style>*{margin:0}svg{display:block;width:${w}px;height:${h}px}</style>` + html);
    const buf = await p.screenshot({ omitBackground: true });
    for (const o of outs) { fs.mkdirSync(path.dirname(o), { recursive: true }); fs.writeFileSync(o, buf); }
    await p.close();
  };
  for (const [f, w, h, outs] of jobs) await shot(fs.readFileSync(path.join(__dirname, f), 'utf8'), w, h, outs);
  await shot('<div style="width:220px;height:4px;background:#22d3ee"></div>', 220, 4, [D + '/plymouth/themes/mavos/bar.png']);
  await b.close();
})();
