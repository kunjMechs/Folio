import { useEffect, useRef, useState } from "react";
import { Box, RotateCcw } from "lucide-react";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
export default function Model() {
  const ref = useRef<HTMLDivElement>(null);
  const reset = useRef(() => {});
  const [available, setAvailable] = useState(false);
  const [status, set] = useState("Choose a .step or .stp file up to 25 MB."),
    [mesh, update] = useState<any>();
  async function read(file: File) {
    const body = new FormData();
    body.append("file", file);
    set("Reading model…");
    update(null);
    setAvailable(false);
    try {
      const res = await fetch("/api/model", { method: "POST", body }),
        data = await res.json();
      if (!res.ok) throw Error(data.detail);
      update(data);
      set(
        data.bounds.map((v: number) => +v.toFixed(3)).join(" × ") +
          " mm · " +
          data.solids +
          (data.solids === 1 ? " solid" : " solids"),
      );
    } catch (e: any) {
      set(e.message);
    }
  }
  useEffect(() => {
    if (!mesh || !ref.current) return;
    const host = ref.current;
    host.replaceChildren();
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
      renderer.setClearColor(0x132f51);
      host.append(renderer.domElement);
      const geo = new THREE.BufferGeometry();
      geo.setAttribute(
        "position",
        new THREE.Float32BufferAttribute(mesh.vertices.flat(), 3),
      );
      geo.setIndex(mesh.faces.flat());
      geo.center();
      const mat = new THREE.MeshStandardMaterial({
        color: 0x9cc8ff,
        side: THREE.DoubleSide,
        roughness: 0.65,
        flatShading: true,
        polygonOffset: true,
        polygonOffsetFactor: 1,
        polygonOffsetUnits: 1,
      });
      const part = new THREE.Mesh(geo, mat);
      part.scale.setScalar(1 / Math.max(...mesh.bounds));
      const edges = new THREE.EdgesGeometry(geo, 27);
      const lines = new THREE.LineBasicMaterial({ color: 0x27486b });
      part.add(new THREE.LineSegments(edges, lines));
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
      controls.saveState();
      reset.current = () => controls.reset();
      const observer = new ResizeObserver(() => {
        if (!host.clientWidth) return;
        camera.aspect = host.clientWidth / 300;
        camera.updateProjectionMatrix();
        renderer.setSize(host.clientWidth, 300);
        draw();
      });
      observer.observe(host);
      setAvailable(true);
      draw();
      return () => {
        observer.disconnect();
        edges.dispose();
        lines.dispose();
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
      <h2>
        <Box />
        STEP inspection
      </h2>
      <p>
        Preview geometry locally with FreeCAD. The model is discarded after
        processing.
      </p>
      <label>
        STEP file
        <input
          type="file"
          disabled={status === "Reading model…"}
          accept=".stp,.step"
          onChange={(e) => e.target.files?.[0] && read(e.target.files[0])}
        />
      </label>
      <p role="status" className="measure">
        {status}
      </p>
      <div className="model" ref={ref} />
      {available && (
        <>
          <p>Drag to orbit · Scroll to zoom</p>
          <button
            className="outline"
            type="button"
            onClick={() => reset.current()}
          >
            <RotateCcw />
            Reset view
          </button>
        </>
      )}
    </>
  );
}
