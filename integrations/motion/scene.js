import * as T from './three.module.js'
import { RoundedBoxGeometry } from './RoundedBoxGeometry.js'

// Seekable: no random numbers, wall clock, accumulated transforms or timers.
const renderer = new T.WebGLRenderer({ antialias: true, alpha: true })
renderer.setSize(1080, 1340)
const gl = renderer.getContext()
const info = gl.getExtension('WEBGL_debug_renderer_info')
window.gpu = gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER)
const canvas = document.createElement('canvas')
canvas.width = 1080
canvas.height = 1920
const ctx = canvas.getContext('2d')
const scene = new T.Scene()
const camera = new T.PerspectiveCamera(37, 1080 / 1340, .1, 80)
camera.position.z = 11
const rig = new T.Group()
scene.add(rig, new T.HemisphereLight(0xe0ffff, 0x8076cc, 1.45))
function key(color, power, x, y, z) {
  const light = new T.DirectionalLight(color, power)
  light.position.set(x, y, z)
  scene.add(light)
}
key(0xfff7ed, 3, -3, 6, 4)
key(0x53dcff, 4, 4, 2, -3)
key(0xff9666, 2, -4, -3, 0)
const shape = new RoundedBoxGeometry(.91, .91, .91, 3, .095)
const blocks = []
for (let i = 0; i < 27; i++) {
  const home = new T.Vector3(i % 3 - 1, Math.floor(i / 3) % 3 - 1, Math.floor(i / 9) - 1)
  const core = i === 13
  const mat = new T.MeshStandardMaterial({
    color: core ? 0xffbd31 : [0x35dec4, 0x129caa, 0x3975cb][home.y + 1],
    metalness: .24, roughness: .32, emissive: core ? 0xff7100 : 0x001426
  })
  const mesh = new T.Mesh(shape, mat)
  rig.add(mesh)
  blocks.push({mesh, home, core})
}
const smooth = x => (x = Math.min(1, Math.max(0, x)), x*x*(3-2*x))
function label(text, y, size, color, weight = 700) {
  ctx.fillStyle = color
  ctx.textAlign = 'center'
  do {
    ctx.font = weight + ' ' + size-- + 'px "Arial", "Myanmar Text", "Noto Sans Myanmar", sans-serif'
  } while (ctx.measureText(text).width > 886 && size >= 38)
  if (ctx.measureText(text).width > 886) throw Error('Shorten caption or title: outside safe area')
  ctx.fillText(text, 540, y)
}

window.draw = ({beat, index, count, t, u}) => {
  const {scene: shot, title, caption} = beat
  const orbit = shot === 'orbit'
  const spread = shot === 'solid' ? 0 : shot === 'explode' ? smooth(u / .53)
    : orbit ? 1 : 1 - smooth((u - .09) / .59)
  const isolate = orbit ? smooth(u * 4) * smooth((1-u) * 4) : 0
  rig.rotation.set(.46 + .13*Math.sin(t*1.7), .42 + t*.68, -.12 + .09*Math.sin(t))
  rig.scale.setScalar(.99 - spread*.22 + isolate*.13)
  blocks.forEach(({mesh, home, core}, i) => {
    mesh.position.copy(home).multiplyScalar(1 + spread*.64)
    if (!core) {
      const a = i * 2.4 + t
      const r = 2.35 + .42*Math.cos(i*4)
      mesh.position.lerp(new T.Vector3(Math.cos(a)*r, Math.sin(a)*r, Math.sin(i)*.45)
        .applyQuaternion(rig.quaternion.clone().invert()), isolate)
    }
    mesh.scale.setScalar(core ? 1 + isolate*.75 : 1 - isolate*.7)
    mesh.rotation.set(spread*.24*Math.sin(i+t), spread*.3*Math.cos(i-t), isolate*i)
  })
  renderer.render(scene, camera)
  const bg = ctx.createRadialGradient(540, 940, 40, 540, 940, 1050)
  bg.addColorStop(0, orbit ? '#603429' : '#154461')
  bg.addColorStop(.7, '#091425')
  bg.addColorStop(1, '#050a16')
  ctx.fillStyle = bg
  ctx.fillRect(0, 0, 1080, 1920)
  ctx.fillStyle = '#aadfff35'
  for (let i = 0; i < 180; i++)
    ctx.fillRect((i*317.2)%1080, (i*433 + 1920 - (t*17)%1920)%1920, 3, 3)
  ctx.strokeStyle = '#b2f6ff32'
  ctx.lineWidth = 2
  for (let i = 0; i < 3; i++) {
    ctx.beginPath()
    ctx.ellipse(540, 940, 475+i*38, 207+i*31, -.37+.12*Math.sin(t), 0, Math.PI*2)
    ctx.stroke()
  }
  ctx.drawImage(renderer.domElement, 0, 270)
  const accent = orbit ? '#ffbf4e' : '#65f6da'
  label('FORM   /   ' + String(index+1).padStart(2,'0'), 215, 34, accent)
  label(title, 383 + 30*(1-smooth(u*7)), 130, '#f6fafc', 900)
  label(caption, 1510, 61, '#f6fafc')
  for (let i = 0; i < count; i++) {
    const w = 760/count
    ctx.fillStyle = '#ffffff28'
    ctx.fillRect(160+i*w, 1595, w-6, 8)
    ctx.fillStyle = accent
    ctx.fillRect(160+i*w, 1595, (w-6)*(i < index ? 1 : i === index ? u : 0), 8)
  }
  return canvas.toDataURL('image/jpeg', .96).split(',')[1]
}
