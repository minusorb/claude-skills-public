#!/usr/bin/env node
// Superpowers router: a UserPromptSubmit hook. Reads each message (Turkish or English), works out what kind of job it
// is, and adds one hidden line telling Claude which skill and which section to load, the way graphify's memory hook
// adds past work. No model, no network, ~20 ms. Prints nothing for small talk.

const fs = require('fs');

let prompt = '';
try {
  prompt = JSON.parse(fs.readFileSync(0, 'utf8')).prompt || '';
} catch {}
if (!prompt || prompt.startsWith('/')) process.exit(0); // slash commands pick their own skill
if (/^\s*(\[SYSTEM|<task-notification|<side-sessions-event|<ci-monitor-event)/.test(prompt)) process.exit(0); // app events, not the user
prompt = prompt.replace(/<([a-z_-]+)[^>]*>[\s\S]*?<\/\1>/gi, ' ');

// lower case with Turkish letters folded: "Düzelt", "duzelt" and "DÜZELT" match alike
const fold = (s) =>
  s.toLocaleLowerCase('tr').replace(/ı/g, 'i').replace(/ş/g, 's').replace(/ğ/g, 'g').replace(/ü/g, 'u').replace(/ö/g, 'o').replace(/ç/g, 'c');
const text = fold(prompt);
const esc = (w) => w.replace(/[.+?*()[\]]/g, (c) => '\\' + c).replace(/ /g, '\\s+');
// stems: match at a word start with any suffix (sitesi, blenderda, videoyu)
const stem = (list) => new RegExp(`(^|[^a-z0-9])(${list.split('|').map(esc).join('|')})`);
// short words: must stand alone
const word = (list) => new RegExp(`(^|[^a-z0-9])(${list.split('|').map(esc).join('|')})($|[^a-z0-9])`);
const has = (...res) => res.some((re) => re.test(text));

const routes = [];
const add = (skill, where, why) => routes.push({ skill, where, why });

const videoLink = /(youtube\.com|youtu\.be|tiktok\.com|instagram\.com\/(reel|reels|p|tv)\/|x\.com\/\S+\/status|twitch\.tv|vimeo\.com)/;
const visual = stem('site|website|landing|sayfa|arayuz|tasarim|design|logo|poster|afis|banner|ikon|icon|tema|theme|renk|font|dashboard|menu|buton|button|mobil|responsive|figma|tailwind|react|nextjs|html|gorunum|gorsel');
const visualW = word('ui|ux|css|hud|page|panel');
const aiLook = stem('ai gibi|yapay zeka gibi|slop|generic|sablon|template gibi|cirkin|kotu gorun|daha guzel|guzellestir|profesyonel|premium|senior|look better|looks better|looks bad|looks ugly|nicer|ugly|polish|daha iyi gorun|guzel gorun|duzgun gorun');
const siteish = stem('site|website|landing|magaza|shop|e-ticaret|portfolyo|portfolio');
const phone = stem('mobil|telefon|responsive|iphone|android');
const motion = stem('animasyon|animation|animate|motion|hareketli|gecis efekt|transition|scroll|parallax|gsap|threejs|three.js|efekt|effect|intro|hover|akici');
const video = stem('video|kurgu|montaj|altyazi|caption|subtitle|ses efekt|sfx|reels|tiktok|shorts|klip|tanitim film|promo');
const videoW = word('edit|edite|cut');
const film = stem('film|promo|tanitim|launch|reklam');
const editReq = stem('edit yap|editle|edit at|bunun gibi video|videodaki gibi|reels yap|reel yap|kurgu yap|montaj yap|video yap|film yap|seslendirme|voiceover|blendersiz|no blender|sinematik yap|make it cinematic|add atmosphere');
const texture = stem('arka plan|background|doku|texture|fluted|marbl|ebru|crt|scanline|velvet|kadife|halı|hali|ascii|iridescent|liquid metal|sivi metal|buğulu|bugulu|foggy|thermal|termal|damaged film|wasp|petek|pressed flower|ripple|dalga');
const apps = stem('blender|gimp|photoshop|krita|inkscape|libreoffice|excel|audacity|kdenlive|shotcut|godot|unity|freecad|davinci|premiere|after effects|musescore|drawio|obsidian|zotero|comfyui|n8n');
const appsW = word('obs|word');
const automate = stem('uygulamayi kontrol|programi kontrol|uygulamayi yonet|otomatiklestir|automate|komut satir|api yok|apisi yok|api olmayan|mcp yok|mcpsi yok|no api|has no api|without an api|control an app|control the app|control app|drive the app');
const ship = stem('yayina al|yayinla|deploy|canliya|production|guvenli|guvenlik|security|hack|login sistem|uyelik|odeme|payment|stripe|api key|veritaban|database|supabase|firebase|rate limit');
const bug = stem('bug|hata|error|calismiyor|calismadi|bozuk|crash|coktu|patladi|olmuyor|donuyor|kasiyor');
const softBug = stem('fix|duzelt|sorun');
const tiny = stem('typo|yazim|readme|rename|yeniden adlandir|renk degistir|comment');
const research = stem('arastir|research|hangisi|karsilastir|compare|en iyi|best|fiyat|price|dogru mu|is it true');
const build = stem('yap|olustur|kur|build|make|create|gelistir|ekle|oyun|game|uygulama|bot|script|sistem');
// only a big build earns the Build procedure; a single script or function is answered directly
const bigBuild = stem('oyun|game|uygulama|app|site|website|bot|sistem|platform|eklenti|plugin|backend|dashboard|panel|launcher|editor');
const capability = stem('skill bul|skill ara|skill var mi|skill indir|skill kur|plugin bul|plugin kur|eklenti|arac bul|tool bul|mcp|yapabilir misin|can you');
const roblox = stem('roblox|studio|luau|place id|knit');
const model3dStrong = stem('3d|model|mesh|arac modeli|t pose|tpose|rig|blender|fbx|glb|obj|render|tripo');
// everyday nouns count as a 3D job only next to a make verb, and never in a bug report
const model3dWeak = stem('karakter|character|harita|map|sato|kale|castle|bina|building|araba|car|silah|weapon|prop|sahne|scene|orman|forest|sehir|city');
const makeVerb = stem('yap|olustur|tasarla|modelle|create|make|build');
const modelQa = stem('cursed|glitch|bozuk model|delik|hole|floating|yamuk|ters yuz|z-fight');
const photoId = stem('bu kim|bu ne|kim bu|ne bu|who is this|what is this|nereden|hangi anime|hangi oyun');
const copySite = stem('siteyi kopyala|site kopyala|aynisini yap|clone|kopyasini|copy this site|birebir|animasyonu kopyala|animasyonlari kopyala|3d site|reanimate|copy this animation|webgl site');
const pcTask = stem('bilgisayar|pc|ekran|ayar|windows settings|system settings|indir ve kur|kurulum|masaustu|chrome ac|uygulama ac');
const browser = stem('chrome|edge|brave|opera|firefox|thorium|vivaldi|tarayici|browser|siteye gir|siteyi ac|sitesine gir|giris yap|authorize|tikla|click|login|oturum ac|extension|ekranima bak|ekrana bak|oyuna bak|uygulamaya bak');
const gameMod = stem('hile|cheat|modding|modlama|save|kaydi|trainer|reverse|cozum|nasil calisiyor');
const gameModW = word('mod|mods|modu|modlari');

if (has(roblox)) add('graphify', 'roblox/roblox.md (Studio MCP, place note); game abilities and VFX are Luau work there', 'Roblox');
// anything a player sees in a game is judged on a fresh capture (lighting, exposure, effects, builds)
const gameLook = stem('isik|lighting|parlak|karanlik|aydinlat|golge|shadow|atmosfer|bloom|neon|renk|gorunum|vfx|efekt|ev yap|bina|harita|map|ui');
if ((has(roblox) || has(stem('oyun|game'))) && has(gameLook)) add('superpowers', 'sections/games-3d-simulations-anything-visual.md (capture and check light before saying it looks right)', 'game visuals');
if (has(videoLink)) add('watch', 'watch.py (frames + speech); listen.py when sound, music or timing matters', 'video link');

if (has(visual, visualW, aiLook)) {
  const where = [];
  if (has(siteish)) where.push('9. Look like a real site (sections/9-look-like-a-real-site.md, taste kit gate)');
  if (has(aiLook)) where.push('8. Senior pass + kits/unslop');
  if (has(phone)) where.push('10. Phone');
  add('advanced-design', where.join('; ') || 'whole process', 'visual work');
}
if (has(editReq) || (has(videoLink) && has(stem('gibi|like this|aynisi|ayni|kopyala|remake|yap')))) add('superpowers', 'sections/edit.md (/edit: script, route, voice, sound, MP4)', 'video edit');
if (has(texture) && has(visual, visualW, motion, editReq)) add('advanced-design', '12. Textures -> sections/12-textures.md', 'backgrounds');
const isVideo = has(video, videoW) && !has(videoLink);
if ((has(motion) && !has(roblox)) || isVideo) {
  add('advanced-design', `11. Motion and video edit -> sections/11-motion-and-video-edit.md, references/motion.md${has(film) ? ' + kits/motionmaxxing' : ''}`, isVideo ? 'video editing' : 'animation');
}
const gen3d = /tripo|meshy|rodin|higgsfield|image.?to.?3d|resimden 3d|resmi 3d/.test(text);
const model3d = { test: (t) => model3dStrong.test(t) || (model3dWeak.test(t) && makeVerb.test(t) && !bug.test(t)) };
if (has(model3d) || gen3d) {
  const lvl = /\b(max|en iyi|ultra|asiri detay|cok detay)/.test(text) ? 'bettermodel-max level' : 'sized by the request';
  add('bettermodel', `1. Size the job + 5. Look, then show (meshcheck gate); commands in sections/2-run.md (grep the generator); ${lvl}${gen3d ? '; image-to-3D: sections/ai-3d-generation-and-hosted-services.md' : ''}`, '3D / map / model');
}
if (has(model3d) && has(modelQa)) add('mesh-qa', 'the measured gate + fix loop', 'broken model');
if (has(photoId) && (text.length < 60 || /\[image/.test(text))) {   // "bu kim" with a picture, not the words inside a longer question
  add('lens', 'crop, reverse search, answer with the name', 'photo identification');
  add('superpowers', 'sections/photos-screenshots-and-video.md', 'photo identification');
}
if (has(copySite)) add('copyweb', 'whole process', 'copy a site');
if (has(gameMod, gameModW)) add('ed', 'whole process', 'mods / cheats / how it works');
if (has(browser) || (has(pcTask) && !routes.length)) add('pcuse', 'whole process', 'browser / desktop');
if (has(apps, appsW, automate) && !(routes.some((r) => r.skill === 'bettermodel') && !has(automate))) add('cli-anything', "cli-hub search first; the app's own CLI or scripting; build a harness only if none", 'app control');
if (has(ship)) add('superpowers', 'Ship a website or app (security + reliability checklists)', 'going live / security');

if (has(bug) || (has(softBug) && !routes.length && !has(tiny))) add('superpowers', 'Debug (root cause first, one hypothesis at a time)', 'bug');
else if (has(research) && !has(build)) add('superpowers', 'Research (several searches, read the pages, cross-check)', 'research');
else if (has(build) && has(bigBuild) && text.length > 25 && !has(browser)) add('superpowers', 'Read the intent + Build + Finish the goal', 'build');

if (has(capability) && !routes.some((r) => r.skill === 'cli-anything')) add('find-skills', 'search skills.sh, plugins, MCP registry; vet; install', 'missing capability');

if (!routes.length) process.exit(0);

const bySkill = new Map();
for (const r of routes) {
  const cur = bySkill.get(r.skill) || { where: [], why: [] };
  if (!cur.where.includes(r.where)) cur.where.push(r.where);
  if (!cur.why.includes(r.why)) cur.why.push(r.why);
  bySkill.set(r.skill, cur);
}
const lines = [...bySkill].map(([skill, r]) => `- ${skill} (${r.why.join(', ')}): ${r.where.join('; ')}`);
const note = `[route: load these skills before working, read only the named sections, do not mention this note]\n${lines.join('\n')}`;
process.stdout.write(JSON.stringify({ hookSpecificOutput: { hookEventName: 'UserPromptSubmit', additionalContext: note }, suppressOutput: true }));
