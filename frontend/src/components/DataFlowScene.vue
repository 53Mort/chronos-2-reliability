<template>
  <div class="scene-wrap">
    <div v-if="failed" class="fallback">
      <div v-for="(n, i) in nodes" :key="n.key" class="fallback-node" :style="{ borderColor: n.color }">
        <span class="idx">{{ i + 1 }}</span>
        <span class="fallback-label">{{ n.label }}</span>
        <span class="fallback-detail">{{ n.detail }}</span>
      </div>
      <div class="muted">当前以 2D 节点视图呈现（WebGL 不可用或已强制降级）；预测、校准与导出功能不受影响。</div>
    </div>

    <template v-else>
      <div ref="el" class="scene"></div>
      <div class="hud">
        <div class="legend">
          <span v-for="(s, key) in STATUS" :key="key" class="legend-item">
            <i :style="{ background: s.color }"></i>{{ s.label }}
          </span>
        </div>
        <div class="scene-hint muted">拖拽旋转 · 滚轮缩放 · 点击节点查看详情</div>
        <div v-if="selected" class="detail">
          <div class="detail-title">
            {{ selected.label }}
            <span class="tag" :class="statusClass(selected.status)">{{ STATUS[selected.status]?.label ?? selected.status }}</span>
          </div>
          <div class="muted">{{ selected.detail }}</div>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import type { Stage, StageStatus } from '../api'

const props = defineProps<{ stages: Stage[] }>()

const el = ref<HTMLDivElement>()
const failed = ref(false)
const selected = ref<{ label: string; detail: string; status: StageStatus } | null>(null)

const STATUS: Record<StageStatus, { color: string; label: string }> = {
  ok: { color: '#45d6a3', label: '正常' },
  warn: { color: '#ffb84d', label: '注意' },
  error: { color: '#ff6b6b', label: '异常' },
  idle: { color: '#4f9cff', label: '待运行' },
}

const statusClass = (status: StageStatus) =>
  status === 'ok' ? 'ok' : status === 'error' ? 'bad' : ''

const nodes = computed(() =>
  props.stages.map((s) => ({
    key: s.key,
    label: s.label,
    detail: s.detail,
    status: s.status,
    color: STATUS[s.status]?.color ?? '#6b7f9e',
  })),
)

let renderer: THREE.WebGLRenderer | null = null
let controls: OrbitControls | null = null
let frame = 0
let onResize: (() => void) | null = null
let cleanup: (() => void) | null = null

function makeLabel(text: string): THREE.Sprite {
  const canvas = document.createElement('canvas')
  canvas.width = 384
  canvas.height = 96
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = '#e6edf7'
  ctx.font = '600 34px "Microsoft YaHei", sans-serif'
  ctx.textAlign = 'center'
  ctx.textBaseline = 'middle'
  ctx.fillText(text, 192, 48)
  const sprite = new THREE.Sprite(
    new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(canvas), transparent: true, depthWrite: false }),
  )
  sprite.scale.set(1.9, 0.475, 1)
  return sprite
}

onMounted(() => {
  if (!el.value) return
  if (new URLSearchParams(window.location.search).get('fallback') === '1') {
    failed.value = true
    return
  }

  let webgl: THREE.WebGLRenderer
  try {
    webgl = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  } catch {
    failed.value = true
    return
  }
  renderer = webgl
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  const width = el.value.clientWidth
  const height = el.value.clientHeight
  renderer.setSize(width, height)
  el.value.appendChild(renderer.domElement)

  const scene = new THREE.Scene()
  scene.fog = new THREE.FogExp2(0x0b0f17, 0.028)

  const camera = new THREE.PerspectiveCamera(50, width / height, 0.1, 200)
  camera.position.set(0, 3.0, width / height < 1.4 ? 11.5 : 6.4)
  camera.lookAt(0, 0, 0)

  controls = new OrbitControls(camera, renderer.domElement)
  controls.target.set(0, 0, 0)
  controls.enableDamping = true
  controls.dampingFactor = 0.08
  controls.enablePan = false
  controls.minDistance = 4.5
  controls.maxDistance = 18
  controls.minPolarAngle = Math.PI * 0.18
  controls.maxPolarAngle = Math.PI * 0.62
  controls.autoRotate = true
  controls.autoRotateSpeed = 0.55

  scene.add(new THREE.AmbientLight(0xffffff, 0.55))
  const keyLight = new THREE.DirectionalLight(0xffffff, 1.15)
  keyLight.position.set(5, 7, 6)
  scene.add(keyLight)
  const rim = new THREE.PointLight(0x4f9cff, 12, 22, 2)
  rim.position.set(-6, 3, -4)
  scene.add(rim)

  // 星空背景
  const starCount = 700
  const starPos = new Float32Array(starCount * 3)
  for (let i = 0; i < starCount; i++) {
    const r = 14 + Math.random() * 10
    const theta = Math.random() * Math.PI * 2
    const phi = Math.acos(2 * Math.random() - 1)
    starPos[i * 3] = r * Math.sin(phi) * Math.cos(theta)
    starPos[i * 3 + 1] = Math.abs(r * Math.cos(phi)) * 0.6
    starPos[i * 3 + 2] = r * Math.sin(phi) * Math.sin(theta)
  }
  const starGeo = new THREE.BufferGeometry()
  starGeo.setAttribute('position', new THREE.BufferAttribute(starPos, 3))
  scene.add(
    new THREE.Points(
      starGeo,
      new THREE.PointsMaterial({ color: 0x3f6fa8, size: 0.06, transparent: true, opacity: 0.85 }),
    ),
  )

  // 地面网格
  const grid = new THREE.GridHelper(30, 30, 0x1e2f4a, 0x131d2e)
  grid.position.y = -1.75
  ;(grid.material as THREE.Material).transparent = true
  ;(grid.material as THREE.Material).opacity = 0.55
  scene.add(grid)

  const group = new THREE.Group()
  scene.add(group)

  const spacing = 1.9
  const cores: THREE.Mesh[] = []
  const cages: THREE.Mesh[] = []
  const rings: THREE.Mesh[] = []
  const positions: THREE.Vector3[] = []

  nodes.value.forEach((node, i) => {
    const x = (i - (nodes.value.length - 1) / 2) * spacing
    const y = i % 2 === 0 ? 0.32 : -0.28
    const pos = new THREE.Vector3(x, y, 0)
    positions.push(pos)

    const color = new THREE.Color(node.color)

    const core = new THREE.Mesh(
      new THREE.IcosahedronGeometry(0.4, 0),
      new THREE.MeshStandardMaterial({
        color: 0x0d1524,
        emissive: color,
        emissiveIntensity: 0.95,
        metalness: 0.55,
        roughness: 0.28,
      }),
    )
    core.position.copy(pos)
    core.userData = { label: node.label, detail: node.detail, status: node.status }
    group.add(core)
    cores.push(core)

    const cage = new THREE.Mesh(
      new THREE.IcosahedronGeometry(0.62, 1),
      new THREE.MeshBasicMaterial({ color, wireframe: true, transparent: true, opacity: 0.24 }),
    )
    cage.position.copy(pos)
    group.add(cage)
    cages.push(cage)

    const ring = new THREE.Mesh(
      new THREE.TorusGeometry(0.74, 0.012, 8, 72),
      new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.55 }),
    )
    ring.position.copy(pos)
    ring.rotation.x = Math.PI / 2.4
    group.add(ring)
    rings.push(ring)

    const beam = new THREE.Mesh(
      new THREE.CylinderGeometry(0.018, 0.018, 2.1, 8),
      new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.14 }),
    )
    beam.position.set(x, y - 1.05, 0)
    group.add(beam)

    const label = makeLabel(node.label)
    label.position.set(x, y + 0.95, 0)
    group.add(label)
  })

  // 连接管道 + 流动粒子
  type Flow = { mesh: THREE.Mesh; curve: THREE.QuadraticBezierCurve3; t: number; speed: number }
  const flows: Flow[] = []
  for (let i = 1; i < positions.length; i++) {
    const a = positions[i - 1]
    const b = positions[i]
    const mid = a.clone().add(b).multiplyScalar(0.5)
    mid.y += 0.45
    const curve = new THREE.QuadraticBezierCurve3(a, mid, b)
    group.add(
      new THREE.Mesh(
        new THREE.TubeGeometry(curve, 36, 0.018, 8, false),
        new THREE.MeshBasicMaterial({ color: 0x2f4f7d, transparent: true, opacity: 0.6 }),
      ),
    )
    const dot = new THREE.Mesh(
      new THREE.SphereGeometry(0.055, 12, 12),
      new THREE.MeshBasicMaterial({ color: 0x8fc2ff, transparent: true, opacity: 0.9 }),
    )
    group.add(dot)
    flows.push({ mesh: dot, curve, t: i / positions.length, speed: 0.16 })
  }

  // 交互：悬停高亮 + 点击选中
  const raycaster = new THREE.Raycaster()
  const pointer = new THREE.Vector2()
  let hovered: THREE.Mesh | null = null

  const onPointerMove = (event: PointerEvent) => {
    if (!renderer) return
    const rect = renderer.domElement.getBoundingClientRect()
    pointer.x = ((event.clientX - rect.left) / rect.width) * 2 - 1
    pointer.y = -((event.clientY - rect.top) / rect.height) * 2 + 1
    raycaster.setFromCamera(pointer, camera)
    const hit = raycaster.intersectObjects(cores, false)[0]?.object as THREE.Mesh | undefined

    if (hovered && hovered !== hit) {
      ;(hovered.material as THREE.MeshStandardMaterial).emissiveIntensity = 0.95
    }
    hovered = hit ?? null
    if (hovered) {
      ;(hovered.material as THREE.MeshStandardMaterial).emissiveIntensity = 1.6
      renderer.domElement.style.cursor = 'pointer'
    } else {
      renderer.domElement.style.cursor = 'grab'
    }
  }

  const onClick = () => {
    if (!hovered) return
    const data = hovered.userData as { label: string; detail: string; status: StageStatus }
    selected.value = { label: data.label, detail: data.detail, status: data.status }
  }

  renderer.domElement.addEventListener('pointermove', onPointerMove)
  renderer.domElement.addEventListener('click', onClick)
  renderer.domElement.style.cursor = 'grab'

  onResize = () => {
    if (!renderer || !el.value) return
    const { clientWidth: w, clientHeight: h } = el.value
    renderer.setSize(w, h)
    camera.aspect = w / h
    camera.updateProjectionMatrix()
  }
  window.addEventListener('resize', onResize)

  const clock = new THREE.Clock()
  const animate = () => {
    const dt = clock.getDelta()
    const t = clock.getElapsedTime()

    cores.forEach((core, i) => {
      core.rotation.y = t * 0.45 + i
      core.rotation.x = Math.sin(t * 0.6 + i) * 0.18
    })
    cages.forEach((cage, i) => {
      cage.rotation.y = -t * 0.22 + i
      cage.rotation.z = t * 0.12
    })
    rings.forEach((ring, i) => {
      ring.rotation.z = t * (0.5 + i * 0.07)
      ring.rotation.y = Math.sin(t * 0.4 + i) * 0.35
    })
    flows.forEach((flow) => {
      flow.t = (flow.t + dt * flow.speed) % 1
      flow.mesh.position.copy(flow.curve.getPoint(flow.t))
    })

    controls?.update()
    renderer?.render(scene, camera)
    frame = requestAnimationFrame(animate)
  }
  animate()

  cleanup = () => {
    cancelAnimationFrame(frame)
    if (onResize) window.removeEventListener('resize', onResize)
    if (renderer) {
      renderer.domElement.removeEventListener('pointermove', onPointerMove)
      renderer.domElement.removeEventListener('click', onClick)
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
  }
})

onBeforeUnmount(() => cleanup?.())
</script>

<style scoped>
.scene-wrap {
  height: 380px;
  position: relative;
}

.scene {
  width: 100%;
  height: 100%;
}

.hud {
  position: absolute;
  inset: auto 0 0 0;
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 8px 16px;
  pointer-events: none;
  font-size: 12px;
}

.legend {
  display: flex;
  gap: 12px;
  order: 3;
  margin-left: auto;
}

.legend-item {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  color: var(--muted);
}

.legend-item i {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  display: inline-block;
}

.hint,
.scene-hint {
  order: 2;
}

.detail {
  order: 1;
  flex: 1 1 220px;
  background: rgba(13, 21, 36, 0.9);
  border: 1px solid rgba(56, 120, 200, 0.4);
  border-radius: 8px;
  padding: 8px 10px;
  pointer-events: auto;
}

.detail-title {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 4px;
  color: #dbe9ff;
  font-size: 13px;
}

.fallback {
  height: 100%;
  display: flex;
  flex-direction: column;
  gap: 8px;
  justify-content: center;
}

.fallback-node {
  border: 1px solid #223047;
  border-radius: 8px;
  padding: 10px 14px;
  font-size: 13px;
  background: #0f1520;
  display: flex;
  align-items: center;
  gap: 10px;
}

.fallback-label {
  flex: 0 0 auto;
}

.fallback-detail {
  margin-left: auto;
  color: var(--muted);
  font-size: 12px;
  text-align: right;
}

.idx {
  display: inline-block;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: #1d2b42;
  text-align: center;
  font-size: 11px;
  line-height: 18px;
  margin-right: 10px;
  color: #8fa3bf;
}
</style>
