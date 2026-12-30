// The orb is decorative. Its motion never drives microphone or command state.
(() => {
  "use strict";
  const canvas = document.getElementById("canvasOne");
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  const tau = Math.PI * 2;
  const size = 540;
  const ring = document.createElement("canvas");
  const dial = ring.getContext("2d");
  let frame = 0, last = 0, time = 0, visible = false;

  // Pre-render the fine tick marks and reticle just once per resolution.
  function renderDial() {
    ring.width = ring.height = canvas.width;
    dial.setTransform(ring.width / size, 0, 0, ring.width / size, ring.width / 2, ring.width / 2);
    function arc(radius, start, end, color, width) {
      dial.beginPath();
      dial.arc(0, 0, radius, start, end);
      dial.strokeStyle = color;
      dial.lineWidth = width;
      dial.stroke();
    }
    arc(187, 0, tau, "#4abdff55", 0.8);
    arc(221, 0, tau, "#6ecbff44", 0.7);
    arc(239, 0, tau, "#468ed92c", 0.8);
    for (let i = 0; i < 180; i++) {
      const major = i % 15 === 0;
      dial.fillStyle = major ? "#a4eeff" : i % 5 === 0 ? "#66c9ffac" : "#64c6ff60";
      dial.fillRect(-0.6, 209, 1.2, major ? 9 : i % 5 === 0 ? 6 : 3);
      if (major) {
        arc(198, 0.036, 0.47, "#388ff384", 1);
        arc(198, 0.036, 0.16, "#5cdcff", 1.6);
      }
      if (i % 45 === 0) {
        arc(239, -0.32, 0.32, "#4caaff80", 1.4);
        arc(239, -0.09, 0.09, "#6edbff", 2.1);
        dial.fillRect(-2, 237, 4, 4);
        dial.fillRect(-0.5, 246, 1, 9);
      }
      dial.rotate(tau / 180);
    }
  }

  // Rotate points on a sphere. Precompute latitude, longitude and latitude
  // harmonics so that the only per-point work each frame is projection.
  const points = [];
  const lines = 48, columns = 96;
  for (let row = 0; row < lines; row++) {
    const lat = Math.PI * ((row + 0.5) / lines - 0.5);
    const radius = 151 * Math.cos(lat);
    for (let j = 0; j < columns; j++) {
      const angle = j * tau / columns;
      points.push([radius * Math.cos(angle), 151 * Math.sin(lat), radius * Math.sin(angle),
        Math.sin(angle * 3 + lat * 5), Math.cos(angle * 3 + lat * 5)]);
    }
  }
  let aperture=0, level=0;
  function draw() {
    const mode = document.body.dataset.activity;
    const active = mode==="listen" || mode==="think";
    const blend = reduced.matches ? 1 : .15;
    aperture += ((active ? 1 : 0)-aperture)*blend;
    const loud = mode==="listen" ? (window.orbLevel || .03) : mode==="speak" ? .4+.3*Math.sin(time*.007) : .02;
    level += (loud-level)*blend;
    const t = time * 0.001;
    ctx.clearRect(-270, -270, size, size);
    ctx.drawImage(ring, -270, -270, size, size);
    ctx.save();
    ctx.rotate(t * 0.07);
    for (let i = 0; i < 3; i++) {
      ctx.beginPath();
      ctx.arc(0, 0, 221, 0, 0.55);
      ctx.strokeStyle = "#70deff";
      ctx.lineWidth = 1.4;
      ctx.stroke();
      ctx.fillStyle = "#b1f9ff";
      ctx.beginPath();
      ctx.arc(221, 0, 3, 0, tau);
      ctx.fill();
      ctx.rotate(tau / 3);
    }
    ctx.restore();

    ctx.save();
    ctx.globalCompositeOperation = "lighter";
    ctx.rotate(-0.25 + 0.13 * Math.sin(t * 0.36));
    const sy = Math.sin(t * 0.21), cy = Math.cos(t * 0.21);
    const sx = Math.sin(t * 0.37) * 0.32, cx = Math.sqrt(1 - sx * sx);
    const wave = Math.sin(t * 0.9), phase = Math.cos(t * 0.9);
    ctx.fillStyle = "#36b8ff";
    const small=canvas.width<230;
    const stride=small ? 5 : 1;
    for (let n=0; n<points.length; n+=stride) {
      const [x,y,z,a,b]=points[n];
      const depth = x * sy + z * cy;
      const dy = y + (a * phase + b * wave) * 15;
      const dz = depth * cx - dy * sx;
      const k = 720 / (740 - dz);
      ctx.globalAlpha = dz < 0 ? 0.17 : 0.77 - dz / 440;
      const px=(x * cy - z * sy)*k, py=(dy*cx+depth*sx)*k;
      const r = Math.sqrt(px*px + py*py) || 1;
      const radial = 128 + 18*a + 15*b + 17*Math.sin(7*a + t*2.8) + level*(32+12*b);
      const scale = 1 + (radial/r-1)*aperture + level*.13;
      const width=(small ? 3.8 : 1.8)*k;
      ctx.fillRect(px*scale, py*scale, width, width);
    }
    // Several interference bands intersect around the core.
    ctx.globalAlpha = 1 - aperture*.70;
    ctx.scale(1+level*.18,1+level*.18);
    for (let n = 0; n < 42; n+=small?5:1) {
      const p = n / 41;
      ctx.beginPath();
      for (let j = 0; j <= 180; j++) {
        const theta = tau * j / 180;
        const r = 127 + 22 * Math.sin(3 * theta + t * 0.55 + p * 2.8)
          + 13 * Math.cos(5 * theta - t * 0.64 - p * 2) + 9 * Math.sin(2 * theta + t);
        ctx.lineTo(r * Math.cos(theta), r * Math.sin(theta));
      }
      ctx.lineWidth = n % 10 === 0 ? 1.3 : 0.7;
      ctx.strokeStyle = n % 10 === 0 ? "#6bdcff8a" : p < 0.5 ? "#0066ff52" : "#20cfff4c";
      ctx.stroke();
    }
    ctx.restore();
  }

  let slowFrames = 0;
  function tick(now) {
    if (now - last >= 1000 / 24 - 1) {
      time += Math.min(now - last, 64);
      slowFrames = now - last > 160 ? slowFrames + 1 : 0;
      last = now;
      draw();
      // Leave a static dial on devices unable to sustain even six frames per second.
      if (slowFrames >= 3) return;
    }
    frame = requestAnimationFrame(tick);
  }
  function sync() {
    cancelAnimationFrame(frame);
    const width = canvas.clientWidth;
    if (!visible || !width || document.hidden || document.querySelector("dialog[open]")) return;
    const px = Math.min(1080, Math.round(width * (window.devicePixelRatio || 1)));
    if (canvas.width !== px || !ring.dataset.ready) {
      canvas.width = canvas.height = px;
      ctx.setTransform(px / size, 0, 0, px / size, px / 2, px / 2);
      renderDial();
      ring.dataset.ready = "true";
    }
    draw();
    last = performance.now();
    if (!reduced.matches) frame = requestAnimationFrame(tick);
  }
  new ResizeObserver(sync).observe(canvas);
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    sync();
  }).observe(canvas);
  new MutationObserver(sync).observe(document.body,{attributes:true,attributeFilter:["data-activity"]});
  const dialogs = new MutationObserver(sync);
  document.querySelectorAll("dialog").forEach(dialog =>
    dialogs.observe(dialog, { attributes: true, attributeFilter: ["open"] }));
  reduced.addEventListener("change", sync);
  document.addEventListener("visibilitychange", sync);
})();
