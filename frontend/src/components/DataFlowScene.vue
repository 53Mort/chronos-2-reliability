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
    <div v-show="!failed" ref="el" class="scene"></div>
  </div>
</template>

<script setup lang="ts">
import * as THREE from 'three'
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import type { Stage } from '../api'

const props = defineProps<{ stages: Stage[] }>()
const el = ref<HTMLDivElement>()
const failed = ref(false)
let renderer: THREE.WebGLRenderer | null = null
let frame = 0
let onResize: (() => void) | null = null

const STATUS_COLORS: Record<string, string> = {
  ok: '#45d6a3',
  warn: '#ffb84d',
  error: '#ff6b6b',
  idle: '#4f9cff',
}

const nodes = computed(() =>
  props.stages.map((s) => ({
    key: s.key,
    label: s.label,
    detail: s.detail,
    color: STATUS_COLORS[s.status] ?? '#6b7f9e',
  })),
)

function makeLabel(text: string) {
  const canvas = document.createElement('canvas')
  canvas.width = 256
  canvas.height = 64
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = '#e6edf7'
  ctx.font = '600 26px "Microsoft YaHei", sans-serif'
  ctx.textAlign = 'center'
  ctx.fillText(text, 128, 40)
  const texture = new THREE.CanvasTexture(canvas)
  const sprite = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, transparent: true }))
  sprite.scale.set(2.2, 0.55, 1)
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
  renderer.setSize(el.value.clientWidth, el.value.clientHeight)

  const scene = new THREE.Scene()
  const camera = new THREE.PerspectiveCamera(55, el.value.clientWidth / el.value.clientHeight, 0.1, 100)
  camera.position.set(0, 2.6, 8.2)
  camera.lookAt(0, 0, 0)
  el.value.appendChild(renderer.domElement)

  scene.add(new THREE.AmbientLight(0xffffff, 0.75))
  const dir = new THREE.DirectionalLight(0xffffff, 1.1)
  dir.position.set(4, 6, 6)
  scene.add(dir)

  const group = new THREE.Group()
  scene.add(group)

  const positions: THREE.Vector3[] = []
  const spacing = 1.85
  nodes.value.forEach((node, i) => {
    const x = (i - (nodes.value.length - 1) / 2) * spacing
    const pos = new THREE.Vector3(x, i % 2 === 0 ? 0.18 : -0.18, 0)
    positions.push(pos)

    const geo = new THREE.BoxGeometry(1.15, 0.6, 0.6)
    const mat = new THREE.MeshStandardMaterial({
      color: 0x16233a,
      emissive: new THREE.Color(node.color),
      emissiveIntensity: 0.55,
      metalness: 0.35,
      roughness: 0.35,
    })
    const box = new THREE.Mesh(geo, mat)
    box.position.copy(pos)
    group.add(box)

    const label = makeLabel(node.label)
    label.position.set(pos.x, pos.y + 0.72, 0)
    group.add(label)

    if (i > 0) {
      const lineGeo = new THREE.BufferGeometry().setFromPoints([positions[i - 1], pos])
      const line = new THREE.Line(
        lineGeo,
        new THREE.LineBasicMaterial({ color: 0x3a5a86, transparent: true, opacity: 0.85 }),
      )
      group.add(line)
    }
  })

  onResize = () => {
    if (!renderer || !el.value) return
    const { clientWidth: w, clientHeight: h } = el.value
    renderer.setSize(w, h)
    camera.aspect = w / h
    camera.updateProjectionMatrix()
  }
  window.addEventListener('resize', onResize)

  const animate = () => {
    group.rotation.y = Math.sin(performance.now() / 2600) * 0.35
    renderer!.render(scene, camera)
    frame = requestAnimationFrame(animate)
  }
  animate()
})

onBeforeUnmount(() => {
  cancelAnimationFrame(frame)
  if (onResize) window.removeEventListener('resize', onResize)
  renderer?.dispose()
})
</script>

<style scoped>
.scene-wrap {
  height: 300px;
  position: relative;
}

.scene {
  width: 100%;
  height: 100%;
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
