import * as THREE from '../vendor/three.module.min.js';

const canvas = document.getElementById('delivery-orb');
if (canvas && window.WebGLRenderingContext) {
  try {
    const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(48, 1, 0.1, 100);
    camera.position.z = 3.6;
    const group = new THREE.Group();
    scene.add(group);

    const core = new THREE.Mesh(
      new THREE.IcosahedronGeometry(1.05, 1),
      new THREE.MeshBasicMaterial({ color: 0xd4af37, wireframe: true, transparent: true, opacity: 0.75 })
    );
    const shell = new THREE.Mesh(
      new THREE.TorusGeometry(1.45, 0.018, 8, 100),
      new THREE.MeshBasicMaterial({ color: 0x9fb4d8, transparent: true, opacity: 0.45 })
    );
    shell.rotation.x = Math.PI / 2.4;
    group.add(core, shell);

    const geometry = new THREE.BufferGeometry();
    const points = [];
    for (let i = 0; i < 180; i += 1) {
      const theta = Math.random() * Math.PI * 2;
      const phi = Math.acos(2 * Math.random() - 1);
      const radius = 1.25 + Math.random() * 0.65;
      points.push(radius * Math.sin(phi) * Math.cos(theta), radius * Math.sin(phi) * Math.sin(theta), radius * Math.cos(phi));
    }
    geometry.setAttribute('position', new THREE.Float32BufferAttribute(points, 3));
    const dust = new THREE.Points(geometry, new THREE.PointsMaterial({ color: 0xf0d98a, size: 0.025, transparent: true, opacity: 0.8 }));
    scene.add(dust);

    const resize = () => {
      const width = canvas.clientWidth || 280;
      const height = canvas.clientHeight || 240;
      renderer.setSize(width, height, false);
      camera.aspect = width / height;
      camera.updateProjectionMatrix();
    };
    resize();
    new ResizeObserver(resize).observe(canvas);

    let frame;
    const animate = (time) => {
      core.rotation.y = time * 0.00035;
      core.rotation.x = time * 0.00017;
      shell.rotation.z = time * 0.00022;
      dust.rotation.y = -time * 0.0001;
      renderer.render(scene, camera);
      frame = requestAnimationFrame(animate);
    };
    frame = requestAnimationFrame(animate);
    window.addEventListener('pagehide', () => cancelAnimationFrame(frame));
  } catch (_) {
    canvas.style.display = 'none';
  }
}
