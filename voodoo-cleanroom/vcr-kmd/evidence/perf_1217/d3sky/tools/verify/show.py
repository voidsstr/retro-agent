import json, sys
txt = open(sys.argv[1]).read()
j = json.loads(txt[txt.index('\n{') + 1:])
print(txt.split('\n')[0])
for lab, r in j.items():
    print('==', lab)
    for k in ('eye_in_brushes', 'proc_area_eye', 'proc_area_feet+1', 'proc_floor_below_eye', 'map_floor_below_eye', 'player_box_overlaps'):
        print('  ', k, r[k])
    for k in ('proc_cull0', 'proc_cull1', 'map_cull0'):
        s = r[k]
        extra = ''
        if 'behind_translucent_sky' in s:
            extra = ' first_sky %.4f behind_transl_sky %.4f' % (s['first_sky_material'], s['behind_translucent_sky'])
        print('  ', k, 'first_claimed %.4f opaque_claimed %.4f void %.4f thirds %s back %.4f%s' % (s['first_claimed'], s['opaque_claimed'], s['void'], s['thirds_top_mid_bottom'], s['backface_first'], extra))
        print('      ', s['top_first'][:7])
