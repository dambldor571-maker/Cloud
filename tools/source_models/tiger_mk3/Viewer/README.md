# Веб-перегляд моделі

Сторінка на three.js: обертання, наближення, вигляд «з текстурами / лише рельєф / без текстур»,
каркас сітки, рівні Master / LOD0 / LOD1 / LOD2 і три розмальовки.

Як зібрати теку для публікації:

```sh
mkdir -p out/lib/addons/{loaders,controls,environments,utils} && cp index.html viewer.js out/
python3 pack.py out            # моделі: models/*.json (геометрія base64) + tex/*.jpg|png
cp ../Textures/Tiger_MkIII_LOD0_BaseColor_NatoOlive.jpg out/tex/lod0_nato.jpg   # так само sand, lod1, lod2,
                                                                               # master_airframe_*, master_equipment_*
npm pack three@0.160.0 && tar xzf three-0.160.0.tgz
cp package/build/three.module.js out/lib/
cp package/examples/jsm/loaders/GLTFLoader.js out/lib/addons/loaders/
cp package/examples/jsm/controls/OrbitControls.js out/lib/addons/controls/
cp package/examples/jsm/environments/RoomEnvironment.js out/lib/addons/environments/
cp package/examples/jsm/utils/BufferGeometryUtils.js out/lib/addons/utils/
```

Моделі перепаковано з GLB у JSON + окремі зображення, бо хостинг сторінки не віддає сторінці файли `.glb`.
Master у веб-перегляді використовує карту нормалей 4096² (`Airframe_Normal_4k.png`), а не 8192² з `Master.glb`.
three.js — ліцензія MIT.
