"use client";
// SPDX-License-Identifier: Apache-2.0
// The live public-log view on /docs/log. The markup is prerendered with its fallback text showing;
// live-log-run.js fills it from the public witness in the browser and refreshes every 20 s.
import { useEffect, useRef } from "react";
import markup from "./live-log-markup.json";
import { run } from "./live-log-run.js";
import "./live-log.css";

export function LiveLog() {
  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const timer = run();
    return () => clearInterval(timer);
  }, []);
  return <div className="aac-log" dangerouslySetInnerHTML={{ __html: markup.html }} />;
}
