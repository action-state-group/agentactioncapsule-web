"use client";
// SPDX-License-Identifier: Apache-2.0
// The interactive capsule on /docs/explore. The markup is prerendered (so search and the page's
// markdown twin see it); explore-run.js wires it up in the browser.
import { useEffect, useRef } from "react";
import markup from "./explore-markup.json";
import { run } from "./explore-run.js";
import "./explore.css";

export function Explore() {
  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    run();
  }, []);
  return <div className="aac-explore" dangerouslySetInnerHTML={{ __html: markup.html }} />;
}
