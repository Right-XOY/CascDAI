<script setup lang="ts">
import { computed, onMounted, onBeforeUnmount, ref, useId, watch } from 'vue'
import type { Map as MapLibre } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { Layers, Plus, Minus, Scan, Play, Pause, LocateFixed } from '@lucide/vue'
import { blob } from '@/api/client'
import type { Artifact, Point } from '@/types/models'
import { useApp } from '@/stores/app'
import { num } from '@/utils/format'
const props = defineProps<{
  artifacts: Artifact[]
  playback?: boolean
  estimate?: number
  overview?: boolean
}>()
const relief = useId()
const app = useApp()
const root = ref<HTMLDivElement>(),
  mapRoot = ref<HTMLDivElement>()
const terrain = props.artifacts.find((a) => a.metadata.layer === 'terrain')
const frames = props.artifacts
  .filter((a) => a.metadata.layer === 'depth')
  .sort((a, b) => a.metadata.time_s! - b.metadata.time_s!)
const trackFile = props.artifacts.find((a) => a.kind === 'geojson')
const urls = ref<Record<string, string>>({})
const failed = ref(''),
  loaded = ref(false),
  layers = ref(false),
  expanded = ref(false)
const toggles = ref({
  terrain: true,
  channel: true,
  fluidized: true,
  conservative: true,
  depth: !!props.playback,
})
const labels = {
  terrain: '地形山影',
  channel: '沟道',
  fluidized: '流态化轨',
  conservative: '保守轨',
  depth: '流深图层',
}
const frame = ref(props.playback ? 0 : Math.max(frames.length - 1, 0)),
  playing = ref(false)
let timer: number | undefined
function pause() {
  window.clearInterval(timer)
  playing.value = false
}
function togglePlay() {
  if (playing.value) return pause()
  toggles.value.depth = true
  if (frame.value === frames.length - 1) frame.value = 0
  playing.value = true
  timer = window.setInterval(() => {
    if (++frame.value >= frames.length - 1) pause()
  }, 1100)
}
type Coord = [number, number]
const [west, south, east, north] = terrain?.bounds || [0, 0, 1, 1]
const mercator = (latitude: number) => Math.asinh(Math.tan((latitude * Math.PI) / 180))
const aspect = ((east - west) * Math.PI) / 180 / (mercator(north) - mercator(south))
const xy = ([x, y]: Coord) => [
  ((x - west) / (east - west)) * 1000,
  ((mercator(north) - mercator(y)) / (mercator(north) - mercator(south))) * 1000,
]
const geo = ref<Record<string, Coord[]>>({})
const paths = computed(() =>
  Object.fromEntries(
    Object.entries(geo.value).map(([k, coords]) => [k, coords.map((c) => xy(c).join(',')).join(' ')]),
  ),
)
// Interpolate only on the measured D8 channel. A coarse sample cannot define a new flooded polygon.
const endpoint = computed(() => {
  if (props.estimate == null || !geo.value.channel) return
  let left = props.estimate
  const line = geo.value.channel
  for (let i = 1; i < line.length; i++) {
    const [a, b] = line[i - 1],
      [x, y] = line[i]
    const d = 111.195 * Math.hypot((x - a) * Math.cos(((b + y) * Math.PI) / 360), y - b)
    if (left <= d && d > 0) return { lon: a + ((x - a) * left) / d, lat: b + ((y - b) * left) / d }
    left -= d
  }
})
const marks = computed(() =>
  [
    { p: app.current?.location, name: '源区', kind: 'source' },
    {
      p: app.current?.gully_location,
      name: app.current?.disaster_type === 'chain' ? '口岸' : '承灾体',
      kind: 'port',
    },
    { p: endpoint.value, name: '试算约 ' + num(props.estimate) + ' km', kind: 'trial' },
  ].filter((m) => m.p),
)
function labelStyle(point: Point) {
  const [x, y] = xy([point.lon, point.lat])
  return { left: x / 10 + '%', top: y / 10 + '%' }
}
const plane = ref({ width: '100%', height: '100%', transform: '' })
// Horizontal distance at the midpoint of the snapshot, in the same projection as the overlay.
const scale = computed(() => {
  const km = 111.195 * (east - west) * Math.cos(((north + south) * Math.PI) / 360)
  const pxPerKm = parseFloat(plane.value.width) / km
  const maxLength = Math.min(88 / pxPerKm, km * 0.12)
  const unit = 10 ** Math.floor(Math.log10(maxLength))
  const length = unit * (maxLength >= 5 * unit ? 5 : maxLength >= 2 * unit ? 2 : 1)
  return {
    width: length * pxPerKm + 'px',
    label: length < 1 ? Math.round(length * 1000) + ' m' : length + ' km',
  }
})
let map: MapLibre | undefined,
  resize: ResizeObserver | undefined,
  fallbackZoom = 1
// Preserve the east and west edges on portrait screens, including the source marker.
const fittedWidth = (width: number, height: number) =>
  props.playback
    ? Math.min(width, (height - 20) * aspect)
    : Math.min(width * 1.04, Math.max(width, height * aspect))
function position() {
  if (!root.value) return
  const { width, height } = root.value.getBoundingClientRect()
  const w = fittedWidth(width, height) * fallbackZoom,
    h = w / aspect
  const a = map?.project([west, north]) || { x: (width - w) / 2, y: (height - h) / 2 }
  const b = map?.project([east, south]) || { x: a.x + w, y: a.y + h }
  plane.value = {
    width: b.x - a.x + 'px',
    height: b.y - a.y + 'px',
    transform: 'translate(' + a.x + 'px,' + a.y + 'px)',
  }
}
function fit() {
  fallbackZoom = 1
  if (map && root.value) {
    map.resize()
    const { clientWidth: w, clientHeight: h } = root.value
    const scale = fittedWidth(w, h) / (east - west)
    const zoom = Math.log2((scale * 360) / 512)
    map.jumpTo({ center: [(west + east) / 2, (south + north) / 2], zoom })
  }
  position()
}
function zoom(delta: number) {
  if (map) map.zoomTo(map.getZoom() + delta, { duration: 160 })
  else {
    fallbackZoom = Math.min(3, Math.max(0.65, fallbackZoom * 2 ** delta))
    position()
  }
}
watch(endpoint, (marker) => {
  if (marker) fit()
})
const controller = new AbortController()
const asset = (a: Artifact) => blob('/media/' + a.storage_uri, controller.signal)
async function imageAsset(a: Artifact) {
  if (urls.value[a.name]) return
  const img = await asset(a)
  if (!controller.signal.aborted) urls.value[a.name] = URL.createObjectURL(img)
}
const frameError = ref(''),
  loadingFrames = ref(false)
async function loadFrames() {
  if (!frames.length || loadingFrames.value) return
  frameError.value = ''
  loadingFrames.value = true
  try {
    await Promise.all((props.playback ? frames : [frames[frame.value]]).map(imageAsset))
  } catch {
    pause()
    frameError.value = '流深图层加载失败，仍可查看地形和轨迹。'
  } finally {
    loadingFrames.value = false
  }
}
watch(
  () => toggles.value.depth,
  (enabled) => {
    if (!enabled) pause()
    else if (loaded.value) void loadFrames()
  },
)
async function load() {
  failed.value = ''
  loaded.value = false
  try {
    if (!terrain || !trackFile) throw new Error('该快照没有可用地图产物')
    const [file] = await Promise.all([asset(trackFile), imageAsset(terrain)])
    const data = JSON.parse(await file.text())
    for (const f of data.features) geo.value[f.properties.key] = f.geometry.coordinates
    loaded.value = true
    if (toggles.value.depth) void loadFrames()
  } catch (e) {
    failed.value = (e as Error).message
  }
}
onMounted(async () => {
  resize = new ResizeObserver(fit)
  resize.observe(root.value!)
  void load()
  try {
    const lib = await import('maplibre-gl')
    if (!mapRoot.value || !document.createElement('canvas').getContext('webgl2')) return
    map = new lib.Map({
      container: mapRoot.value,
      style: { version: 8, sources: {}, layers: [] },
      attributionControl: false,
      dragRotate: false,
      pitchWithRotate: false,
      touchPitch: false,
      keyboard: true,
      scrollZoom: false,
      renderWorldCopies: false,
    })
    map.touchZoomRotate.disableRotation()
    map.keyboard.disableRotation()
    map.on('move', position)
    fit()
  } catch {
    map?.remove()
    map = undefined
    fit()
  }
})
onBeforeUnmount(() => {
  pause()
  resize?.disconnect()
  map?.remove()
  controller.abort()
  Object.values(urls.value).forEach((u) => URL.revokeObjectURL(u))
})
</script>
<template>
  <div
    class="map-block"
    :class="{ expanded, 'play-map': playback, 'overview-map': overview }"
    @keydown.esc="
      () => {
        expanded = false
        layers = false
      }
    "
  >
    <div class="terrain" ref="root">
      <div class="engine" ref="mapRoot"></div>
      <svg v-if="overview" width="0" height="0" aria-hidden="true" class="relief">
        <filter :id="relief" color-interpolation-filters="sRGB">
          <feComponentTransfer>
            <feFuncR type="table" tableValues=".29 .43 .55 .69 .81 .91 .98" />
            <feFuncG type="table" tableValues=".42 .57 .68 .77 .84 .91 .98" />
            <feFuncB type="table" tableValues=".42 .55 .63 .70 .76 .83 .93" />
          </feComponentTransfer>
        </filter>
      </svg>
      <div class="plane data-enter" :style="plane" v-if="loaded && terrain">
        <img
          v-show="toggles.terrain"
          class="hill"
          :src="urls[terrain.name]"
          alt="快照地形山影"
          :style="overview ? { filter: 'url(#' + relief + ')' } : undefined"
        />
        <img
          v-if="toggles.depth && frames[frame] && urls[frames[frame].name]"
          :src="urls[frames[frame].name]"
          alt="流态化轨流深"
        />
        <svg viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-label="沟道和双轨沿程投影">
          <template v-for="k in ['channel', 'fluidized', 'conservative'] as const" :key="k">
            <g v-if="toggles[k] && paths[k]" :class="k">
              <polyline :points="paths[k]" class="casing" />
              <polyline :points="paths[k]" />
            </g>
          </template>
        </svg>
        <div v-for="m in marks" :key="m.kind" class="pin" :class="m.kind" :style="labelStyle(m.p!)">
          <span>{{ m.name }}</span>
        </div>
      </div>
      <template v-if="overview && loaded">
        <div class="north" aria-label="上北下南">
          N
          <svg viewBox="0 0 20 22" aria-hidden="true">
            <path d="M10 0 19 22 10 17 1 22Z" fill="currentColor" />
            <path d="M10 0 19 22 10 17Z" fill="#8ba09a" />
          </svg>
        </div>
        <span class="map-scale" :style="{ width: scale.width }">{{ scale.label }}</span>
      </template>
      <div class="map-controls">
        <button class="icon" aria-label="地图图层" :aria-expanded="layers" @click="layers = !layers">
          <Layers />
        </button>
        <div class="switches stack tight" v-if="layers">
          <label v-for="(label, k) in labels" :key="k" class="row">
            <input type="checkbox" v-model="toggles[k]" :disabled="k === 'depth' && !frames.length" />
            {{ label }}
          </label>
        </div>
        <button
          class="icon"
          :aria-label="expanded ? '退出大图' : '查看大图'"
          @click="expanded = !expanded"
        >
          <Scan />
        </button>
      </div>
      <div class="zoom stack">
        <button class="icon" aria-label="放大" @click="zoom(0.5)"><Plus /></button>
        <button class="icon" aria-label="缩小" @click="zoom(-0.5)"><Minus /></button>
        <button class="icon" aria-label="重置地图" @click="fit"><LocateFixed /></button>
      </div>
      <div v-if="failed" class="empty">
        {{ failed }}
        <button @click="load" class="btn">重试</button>
      </div>
      <div v-else-if="!loaded" class="skeleton" role="status" aria-label="加载地图"></div>
    </div>
    <div v-if="overview" class="map-caption wrap">
      <div class="tracks wrap" v-if="loaded" role="group" aria-label="轨迹图层">
        <template v-for="k in ['channel', 'conservative', 'fluidized'] as const" :key="k">
          <button
            v-if="paths[k]"
            class="row"
            :aria-pressed="toggles[k]"
            @click="toggles[k] = !toggles[k]"
          >
            <i :class="k"></i>
            {{ labels[k] }}
          </button>
        </template>
        <span v-if="toggles.depth && frames.length && !frameError">
          {{ loadingFrames ? '流深加载中…' : '流深 ' + frames[frame].metadata.time_s + ' s' }}
        </span>
      </div>
      <slot />
    </div>
    <div v-else-if="loaded" class="legend wrap">
      <template v-for="k in ['channel', 'conservative', 'fluidized'] as const" :key="k">
        <span v-if="toggles[k] && paths[k]" class="row">
          <i :class="k"></i>
          {{ labels[k] }}
        </span>
      </template>
      <span v-if="toggles.depth && frames.length && !frameError">
        {{ loadingFrames ? '流深加载中…' : '流深 ' + frames[frame].metadata.time_s + ' s' }}
      </span>
    </div>
    <div v-if="frameError && toggles.depth" class="notice">
      {{ frameError }}
      <button class="text" @click="loadFrames">重试</button>
    </div>
    <div v-if="playback && frames.length && loaded" class="row playback">
      <button
        class="icon"
        :aria-label="playing ? '暂停' : '播放流深'"
        :disabled="loadingFrames || !!frameError || frames.length < 2"
        @click="togglePlay"
      >
        <Pause v-if="playing" />
        <Play v-else />
      </button>
      <small>流深</small>
      <input
        type="range"
        aria-label="仿真帧"
        min="0"
        :max="frames.length - 1"
        v-model.number="frame"
        @input="
          () => {
            pause()
            toggles.depth = true
          }
        "
      />
      <b>{{ frames[frame].metadata.time_s }} s</b>
    </div>
    <small v-if="estimate != null && !endpoint">试算终点不在可投影沟道内，仅显示运动距离。</small>
  </div>
</template>
<style scoped lang="scss">
.map-block {
  position: relative;
  container-type: inline-size;
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
  &.expanded {
    overflow: auto;
    position: fixed;
    inset: 0;
    z-index: 50;
    background: white;
    padding: 14px;
  }
}
.terrain {
  flex: 1;
  min-height: max(310px, 45cqw);
  background: #ddebe5;
  position: relative;
  overflow: hidden;
  border-radius: 10px;
  isolation: isolate;
}
.engine,
.plane,
.plane img,
.plane svg,
.terrain > .empty,
.terrain > .skeleton {
  position: absolute;
  inset: 0;
  min-height: 0;
  width: 100%;
  height: 100%;
}
.plane {
  pointer-events: none;
  will-change: transform;
  background: #d3e8dc;
  img.hill {
    opacity: 0.58;
    mix-blend-mode: multiply;
    filter: contrast(0.8) sepia(0.13);
  }
}
.plane svg {
  fill: none;
  stroke-linecap: round;
  stroke-linejoin: round;
  polyline {
    vector-effect: non-scaling-stroke;
    stroke: var(--path);
    stroke-width: 4px;
  }
  .casing {
    stroke: #fffffa;
    stroke-width: 7px;
    opacity: 0.88;
  }
  .conservative polyline {
    stroke-dasharray: 6 5;
    stroke-width: 3.5px;
  }
  .conservative .casing {
    display: none;
  }
  .channel polyline:not(.casing) {
    stroke-width: 3;
  }
}
.channel {
  --path: #46595c;
}
.fluidized {
  --path: #dd6423;
}
.conservative {
  --path: #066458;
}
.pin {
  position: absolute;
  color: #105549;
  border-radius: 50%;
  width: 15px;
  height: 15px;
  background: currentColor;
  border: 3px solid white;
  transform: translate(-50%, -50%);
  box-shadow:
    0 0 0 6px #144c413b,
    0 2px 5px #0004;
  span {
    position: absolute;
    top: 22px;
    left: 50%;
    transform: translateX(-50%);
    padding: 3px 10px;
    background: white;
    white-space: nowrap;
    border-radius: 5px;
    font-size: 12px;
    font-weight: 700;
    box-shadow: 0 2px 6px #10221d30;
  }
  &.source {
    color: #bb4a19;
    box-shadow: 0 0 0 6px #e9712d4d;
  }
  &.port span {
    top: auto;
    bottom: 14px;
    left: -5px;
    transform: translateX(-88%);
  }
  &.trial {
    color: #672755;
    span {
      top: -7px;
      left: 21px;
      transform: none;
    }
  }
}
.map-controls,
.zoom,
.legend,
.switches {
  position: absolute;
  display: flex;
  gap: 7px;
}
.map-controls {
  top: 12px;
  right: 12px;
}
.zoom {
  bottom: 12px;
  right: 12px;
  gap: 3px;
}
.terrain .icon,
.legend,
.switches {
  background: #fffffff5;
  box-shadow: 0 1px 5px #203c3524;
  color: var(--ink);
  border-radius: 7px;
}
.terrain .icon {
  width: 33px;
  min-height: 33px;
  &:hover {
    background: var(--tint);
  }
}
.legend {
  pointer-events: none;
  left: 12px;
  bottom: 12px;
  padding: 8px 12px;
  font-size: 12px;
  gap: 12px;
  max-width: calc(100% - 72px);
  i {
    width: 18px;
    border-top: 3px solid var(--path);
  }
  i.conservative {
    border-top-style: dashed;
  }
  .row {
    gap: 4px;
  }
}
.play-map {
  .legend {
    position: static;
    box-shadow: none;
    padding: 10px 0 0;
    max-width: 100%;
  }
  .terrain {
    min-height: max(220px, 61cqw);
  }
}
.map-block.expanded .terrain {
  min-height: min(65dvh, 62cqw);
}
.overview-map {
  &:not(.expanded) {
    margin-inline: calc(-1 * var(--pad));
    .terrain {
      border-radius: 0;
      min-height: 47cqw;
    }
  }
  .relief {
    position: absolute;
  }
  .plane img.hill {
    opacity: 1;
    mix-blend-mode: normal;
  }
  .channel {
    --path: #3a5762;
  }
  .fluidized {
    --path: #e85f18;
  }
  .conservative {
    --path: #006657;
  }
  .pin {
    width: 17px;
    height: 17px;
    color: #006859;
    &.source {
      color: #ba480e;
    }
    span {
      font-size: 13px;
      padding: 4px 12px;
      box-shadow: 0 1px 5px #132d2652;
    }
  }
  .icon {
    width: 35px;
    min-height: 35px;
  }
}
.north,
.map-scale {
  position: absolute;
  pointer-events: none;
  color: #183831;
  display: grid;
  justify-items: center;
  text-shadow:
    0 0 3px #fff,
    1px 1px 3px #fff;
}
.north {
  top: 14px;
  left: 18px;
  font-size: 13px;
  font-weight: 750;
  svg {
    width: 19px;
    filter: drop-shadow(0 1px 1px white);
  }
}
.map-scale {
  left: 16px;
  bottom: 15px;
  font-size: 12px;
  font-weight: 650;
  white-space: nowrap;
  &::after {
    content: '';
    border: 2px solid currentColor;
    border-top: 0;
    width: 100%;
    height: 4px;
    filter: drop-shadow(0 0 2px white);
  }
}
.map-caption {
  padding: 8px var(--pad);
  min-height: 56px;
  justify-content: space-between;
  gap: 2px 12px;
  font-size: 12px;
}
@media (min-width: 758px) and (max-height: 820px) {
  .overview-map:not(.expanded) .terrain {
    min-height: min(44cqw, max(42cqw, 37dvh));
  }
  .map-caption {
    padding-block: 4px;
    min-height: 46px;
  }
}
.tracks {
  gap: 4px 14px;
  button {
    min-height: 36px;
    gap: 5px;
    &[aria-pressed='false'] {
      color: var(--muted);
      text-decoration: line-through;
      i {
        opacity: 0.3;
      }
    }
    &:hover {
      color: var(--primary);
    }
  }
  i {
    width: 22px;
    border-top: 3px solid var(--path);
    &.conservative {
      border-top-style: dashed;
    }
  }
}
.switches {
  top: 39px;
  right: 0;
  min-width: 136px;
  padding: 14px;
  z-index: 2;
}
.playback {
  padding-top: 10px;
  white-space: nowrap;
  b {
    width: 58px;
    flex: none;
    text-align: center;
  }
}
// Keep controls in the same corner while the sidebar changes the map width.
@media (max-width: 660px), (901px <= width <= 1250px) {
  .north {
    display: none;
  }
  .zoom {
    left: 10px;
    top: 12px;
    right: auto;
    bottom: auto;
    flex-direction: row;
  }
}
@container (max-width: 640px) {
  .overview-map .zoom {
    top: 12px;
    left: 10px;
    bottom: auto;
    right: auto;
    flex-direction: row;
  }
  .north {
    display: none;
  }
}
@container (max-width: 560px) {
  .overview-map:not(.expanded) .terrain {
    min-height: 53cqw;
  }
  .map-caption {
    padding-bottom: 12px;
  }
  .tracks {
    gap: 2px 10px;
    i {
      width: 17px;
    }
  }
  .terrain {
    min-height: max(205px, 55cqw);
  }
  .legend {
    padding: 6px;
    gap: 6px;
    max-width: calc(100% - 22px);
    bottom: 8px;
    left: 10px;
  }
  .legend i {
    width: 11px;
  }
  .source span {
    top: 16px;
    left: -5px;
  }
}
@container (max-width: 480px) {
  .overview-map:not(.expanded) .terrain {
    min-height: 58cqw;
  }
  .overview-map .switches {
    display: grid;
    grid-template-columns: max-content max-content;
    gap: 7px 14px;
    padding: 10px;
  }
}
@container (max-width: 410px) {
  .overview-map {
    .map-controls,
    .zoom {
      top: 7px;
      gap: 3px;
    }
    .zoom {
      left: 7px;
    }
    .map-controls {
      right: 7px;
    }
    .icon {
      width: 32px;
      min-height: 32px;
    }
    .map-scale {
      left: 10px;
      bottom: 8px;
    }
  }
}
</style>
