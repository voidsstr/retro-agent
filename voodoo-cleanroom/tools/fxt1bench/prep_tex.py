import zipfile, io, sys, os
from PIL import Image
out = sys.argv[1]
sel = [
 ('/mnt/retro-share/Files/Games-Library/Doom3/base/pak002.pk4', 'models/monsters/cyberdemon/cyberdemon.tga', 'd3_cyberdemon'),
 ('/mnt/retro-share/Files/Games-Library/Doom3/base/pak002.pk4', 'models/mapobjects/demonmuseum/deadimp_d.tga', 'd3_deadimp_d'),
 ('/mnt/retro-share/Files/Games-Library/Doom3/base/pak002.pk4', 'models/mapobjects/demonmuseum/deadimp_local.tga', 'd3_deadimp_local'),
 ('/mnt/retro-share/Files/Games-Library/Doom3/base/pak004.pk4', 'textures/base_wall/a_r2panel_d.tga', 'd3_r2panel_d'),
 ('/mnt/retro-share/Files/Games-Library/Doom3/base/pak004.pk4', 'textures/base_floor/a_bluetex1a_d02.tga', 'd3_bluetex1a'),
 ('/mnt/retro-share/Files/Games-Library/Doom3/base/pak004.pk4', 'textures/skies/hellsky2.tga', 'd3_hellsky2'),
 ('/mnt/retro-share/Files/Games-Library/Quake3-TeamArena/baseq3/pak0.pk3', 'textures/base_wall/basewall01.jpg', 'q3_basewall01'),
 ('/mnt/retro-share/Files/Games-Library/Quake3-TeamArena/baseq3/pak0.pk3', 'textures/base_wall/atech1_a.jpg', 'q3_atech1_a'),
 ('/mnt/retro-share/Files/Games-Library/Quake3-TeamArena/baseq3/pak0.pk3', 'textures/base_door/shinymetaldoor_outside3a2.tga', 'q3_shinymetaldoor'),
]
for pk, name, tag in sel:
    z = zipfile.ZipFile(pk)
    m = [i for i in z.namelist() if i.lower() == name.lower()][0]
    im = Image.open(io.BytesIO(z.read(m))).convert('RGB')
    w, h = im.size
    if w * h > 1024 * 1024:
        im = im.resize((1024, 1024 * h // w))
        w, h = im.size
    w &= ~7; h &= ~3
    im = im.crop((0, 0, w, h))
    with open(os.path.join(out, tag + '.raw'), 'wb') as f:
        f.write(im.convert('RGBA').tobytes())
    print(tag, w, h)
