import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
export default function Model() {
  const ref = useRef<HTMLDivElement>(null);
  const [status, set] = useState("Drag to orbit · Scroll to zoom"),
    [mesh, update] = useState<any>();
  async function read(file: File) {
    const body = new FormData();
    body.append("file", file);
    set("Reading model…");
    update(null);
    try {
      const res = await fetch("/api/model", { method: "POST", body }),
        data = await res.json();
      if (!res.ok) throw Error(data.detail);
      update(data);
      set(
        data.bounds.map((v: number) => +v.toFixed(3)).join(" × ") +
          " mm · " +
          data.solids +
          " solid(s)",
      );
    } catch (e: any) {
      set(e.message);
    }
  }
  useEffect(() => {
    if (!mesh || !ref.current) return;
    const host = ref.current;
    try {
      const renderer = new THREE.WebGLRenderer({ antialias: true });
      const scene = new THREE.Scene(),
        camera = new THREE.PerspectiveCamera(
          36,
          host.clientWidth / 300,
          0.001,
          100,
        );
      renderer.setSize(host.clientWidth, 300);
      renderer.setPixelRatio(Math.min(2, devicePixelRatio));
      renderer.setClearColor(0x13283b);
      host.append(renderer.domElement);
      const geo = new THREE.BufferGeometry();
      geo.setAttribute(
        "position",
        new THREE.Float32BufferAttribute(mesh.vertices.flat(), 3),
      );
      geo.setIndex(mesh.faces.flat());
      geo.computeVertexNormals();
      geo.center();
      const mat = new THREE.MeshStandardMaterial({
        color: 0x94e4d8,
        side: THREE.DoubleSide,
        roughness: 0.65,
      });
      const part = new THREE.Mesh(geo, mat);
      part.scale.setScalar(1 / Math.max(...mesh.bounds));
      scene.add(part, new THREE.HemisphereLight(0xffffff, 0x73869b, 1.7));
      const light = new THREE.DirectionalLight(0xffffff, 2);
      light.position.set(-2, 1, 4);
      scene.add(light);
      camera.up.set(0, 0, 1);
      camera.position.set(0.83, -1.32, 1.15);
      const controls = new OrbitControls(camera, renderer.domElement);
      controls.update();
      const draw = () => renderer.render(scene, camera);
      controls.addEventListener("change", draw);
      draw();
      return () => {
        controls.dispose();
        geo.dispose();
        mat.dispose();
        renderer.dispose();
        host.replaceChildren();
      };
    } catch {
      host.textContent =
        "WebGL unavailable. Model measurements are shown above.";
    }
  }, [mesh]);
  return (
    <>
      <h2>STEP inspection</h2>
      <label>
        STEP file
        <input
          type="file"
          accept=".stp,.step"
          onChange={(e) => e.target.files?.[0] && read(e.target.files[0])}
        />
      </label>
      <p>{status}</p>
      <div ref={ref} />
      <p>Local FreeCAD preview · 25 MB maximum · no file saved</p>
    </>
  );
}
