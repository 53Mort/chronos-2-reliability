<template>
  <div class="bars-wrap" :style="height ? { height: `${height}px` } : undefined">
    <div ref="el" class="bars"></div>
    <div v-if="hover" class="hud">
      <span class="hud-h">h = {{ hover.horizon }}</span>
      <span class="hud-item">MAE <b>{{ hover.mae.toFixed(4) }}</b></span>
      <span class="hud-item">
        覆盖率
        <b :style="{ color: coverageColor(hover.coverage) }">{{ coverageText(hover.coverage) }}</b>
      </span>
    </div>
    <div v-else class="hud muted">移动鼠标查看逐 horizon 明细</div>
  </div>
</template>

<script setup lang="ts">
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

interface HorizonBar {
  horizon: number
  mae: number
  coverage: number | null
}

const props = withDefaults(defineProps<{ rows: HorizonBar[]; height?: number }>(), { height: 300 })

const el = ref<HTMLDivElement>()
const hover = ref<HorizonBar | null>(null)

let renderer: THREE.WebGLRenderer | null = null
let controls: OrbitControls | null = null
let cleanup: (() => void) | null = null

function coverageColor(v: number | null) {
  if (v == null) return '#6b7f9e'
  if (v < 0.75) return '#ff6b6b'
  if (v < 0.88) return '#ffb84d'
  return '#45d6a3'
}

function coverageText(v: number | null) {
  return v == null ? '—' : `${(v * 100).toFixed(1)}%`
}

function makeLabel(text: string, color: string): THREE.Sprite {
  const canvas = document.createElement('canvas')
  canvas.width = 128
  canvas.height = 64
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = color
  ctx.font = '600 30px "Microsoft YaHei", sans-serif'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.fillText(text, 64, 32)
  const sprite = new THREE.Sprite(
    new THREE.SpriteMaterial({
      map: new THREE.CanvasTexture(canvas),
      transparent: true,
      depthWrite: false,
    }),
  )
  sprite.scale.set(0.86, 0.43, 1)
  return sprite
}

function mount() {
  if (!el.value) return
  const width = el.value.clientWidth || 600
  const height = el.value.clientHeight || props.height
  if (!width || !height) return

  let webgl: THREE.WebGLRenderer
  try {
    webgl = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  } catch {
    return
  }
  renderer = webgl
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  renderer.setSize(width, height)
  el.value.appendChild(renderer.domElement)

  const scene = new THREE.Scene()
  scene.fog = new THREE.FogExp2(0x050b18, 0.04)

  const camera = new THREE.PerspectiveCamera(46, width / height, 0.1, 120)
  camera.position.set(0, 4.7, 9.7)
  camera.lookAt(0, 1.2, 0)

  controls = new OrbitControls(camera, renderer.domElement)
  controls.target.set(0, 1.2, 0)
  controls.enableDamping = true
  controls.dampingFactor = 0.08
  controls.enablePan = false
  controls.minDistance = 6
  controls.maxDistance = 18
  controls.minPolarAngle = Math.PI * 0.18
  controls.maxPolarAngle = Math.PI * 0.46
  controls.autoRotate = false

  scene.add(new THREE.AmbientLight(0x8fb6e8, 0.9))
  const key = new THREE.DirectionalLight(0xbfe4ff, 1.5)
  key.position.set(4, 10, 6)
  scene.add(key)
  const rim = new THREE.PointLight(0x3f8cff, 24, 30, 2)
  rim.position.set(-7, 5, -6)
  scene.add(rim)

  const group = new THREE.Group()
  scene.add(group)

  const rows = props.rows
  const maxMae = Math.max(...rows.map((r) => r.mae), 0.0001)
  const radius = 4.6
  const bars: THREE.Mesh[] = []

  rows.forEach((row, i) => {
    const angle = (i / rows.length) * Math.PI * 2 - Math.PI / 2
    const x = Math.cos(angle) * radius
    const z = Math.sin(angle) * radius
    const barHeight = 0.35 + (row.mae / maxMae) * 3.5
    const color = new THREE.Color(coverageColor(row.coverage))

    const bar = new THREE.Mesh(
      new THREE.BoxGeometry(0.36, barHeight, 0.36),
      new THREE.MeshStandardMaterial({
        color: 0x0e1c33,
        emissive: color,
        emissiveIntensity: 0.85,
        metalness: 0.6,
        roughness: 0.25,
      }),
    )
    bar.position.set(x, barHeight / 2, z)
    bar.userData = row
    group.add(bar)
    bars.push(bar)

    const cap = new THREE.Mesh(
      new THREE.BoxGeometry(0.46, 0.045, 0.46),
      new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.95 }),
    )
    cap.position.set(x, barHeight + 0.02, z)
    group.add(cap)

    const showLabel = rows.length <= 12 || i % 3 === 0 || i === rows.length - 1
    if (showLabel) {
      const label = makeLabel(`h${row.horizon}`, '#7d93b5')
      label.position.set(
        Math.cos(angle) * (radius + 0.95),
        0.12,
        Math.sin(angle) * (radius + 0.95),
      )
      group.add(label)
    }
  })

  // 底座光环
  const base = new THREE.Mesh(
    new THREE.CircleGeometry(radius + 1.4, 96),
    new THREE.MeshBasicMaterial({ color: 0x0a172c, transparent: true, opacity: 0.85 }),
  )
  base.rotation.x = -Math.PI / 2
  base.position.y = -0.02
  scene.add(base)

  const ring = new THREE.Mesh(
    new THREE.RingGeometry(radius - 0.55, radius - 0.42, 96),
    new THREE.MeshBasicMaterial({ color: 0x2f6fd0, transparent: true, opacity: 0.55, side: THREE.DoubleSide }),
  )
  ring.rotation.x = -Math.PI / 2
  ring.position.y = 0.01
  scene.add(ring)

  const outerRing = new THREE.Mesh(
    new THREE.RingGeometry(radius + 1.2, radius + 1.28, 96),
    new THREE.MeshBasicMaterial({ color: 0x1d3554, transparent: true, opacity: 0.9, side: THREE.DoubleSide }),
  )
  outerRing.rotation.x = -Math.PI / 2
  outerRing.position.y = 0.01
  scene.add(outerRing)

  const raycaster = new THREE.Raycaster()
  const pointer = new THREE.Vector2()
  let hovered: THREE.Mesh | null = null

  const onPointerMove = (event: PointerEvent) => {
    if (!renderer) return
    const rect = renderer.domElement.getBoundingClientRect()
    pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1
    pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1
    raycaster.setFromCamera(pointer, camera)
    const hit = raycaster.intersectObjects(bars, false)[0]?.object as THREE.Mesh | undefined

    if (hovered && hovered !== hit) {
      ;(hovered.material as THREE.MeshStandardMaterial).emissiveIntensity = 0.85
    }
    hovered = hit ?? null
    if (hovered) {
      ;(hovered.material as THREE.MeshStandardMaterial).emissiveIntensity = 1.7
      hover.value = hovered.userData as HorizonBar
      renderer.domElement.style.cursor = 'pointer'
    } else {
      hover.value = null
      renderer.domElement.style.cursor = 'grab'
    }
  }
  renderer.domElement.addEventListener('pointermove', onPointerMove)
  renderer.domElement.style.cursor = 'grab'

  const onResize = () => {
    if (!renderer || !el.value) return
    const w = el.value.clientWidth
    const h = el.value.clientHeight
    if (!w || !h) return
    renderer.setSize(w, h)
    camera.aspect = w / h
    camera.updateProjectionMatrix()
  }
  window.addEventListener('resize', onResize)
  const observer = new ResizeObserver(onResize)
  observer.observe(el.value)

  const clock = new THREE.Clock()
  let frame = 0
  const animate = () => {
    const dt = clock.getDelta()
    group.rotation.y += dt * 0.14
    bars.forEach((bar, i) => {
      const mat = bar.material as THREE.MeshStandardMaterial
      if (bar !== hovered) {
        mat.emissiveIntensity = 0.78 + Math.sin(clock.getElapsedTime() * 1.6 + i * 0.5) * 0.12
      }
    })
    controls?.update()
    renderer?.render(scene, camera)
    frame = requestAnimationFrame(animate)
  }
  animate()

  cleanup = () => {
    cancelAnimationFrame(frame)
    window.removeEventListener('resize', onResize)
    observer.disconnect()
    if (renderer) {
      renderer.domElement.removeEventListener('pointermove', onPointerMove)
      renderer.domElement.remove()
    }
    controls?.dispose()
    scene.traverse((obj) => {
      const mesh = obj as THREE.Mesh
      mesh.geometry?.dispose?.()
      const material = mesh.material as THREE.Material | THREE.Material[] | undefined
      if (Array.isArray(material)) material.forEach((m) => m.dispose())
      else material?.dispose?.()
    })
    renderer?.dispose()
    renderer = null
    controls = null
  }
}

onMounted(() => {
  requestAnimationFrame(mount)
})

watch(
  () => props.rows.map((r) => `${r.horizon}:${r.mae}:${r.coverage}`).join('|'),
  (next, prev) => {
    if (next === prev) return
    cleanup?.()
    cleanup = null
    hover.value = null
    mount()
  },
)

onBeforeUnmount(() => cleanup?.())
</script>

<style scoped>
.bars-wrap {
  position: relative;
  height: 300px;
}

.bars {
  width: 100%;
  height: 100%;
}

.hud {
  position: absolute;
  left: 0;
  bottom: 0;
  display: flex;
  align-items: center;
  gap: 14px;
  font-size: 12px;
  color: #7d93b5;
  pointer-events: none;
}

.hud-h {
  color: #45d6ff;
  font-weight: 700;
  letter-spacing: 0.5px;
}

.hud-item b {
  color: #dbe9ff;
  font-weight: 600;
  margin-left: 4px;
}

.muted {
  color: #55708f;
  font-size: 11px;
}
</style>
