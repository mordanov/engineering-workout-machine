import { useEffect, useState } from "react";

export default function App() {
  const [lesson, setLesson] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();

    fetch("./api/demo", { signal: controller.signal })
      .then((response) => {
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        return response.json();
      })
      .then(setLesson)
      .catch((cause) => {
        if (controller.signal.aborted || cause?.name === "AbortError") return;
        setError(cause.message);
      });

    return () => controller.abort();
  }, []);

  if (error) {
    return (
      <main>
        <p role="alert">Lab unavailable: {error}</p>
      </main>
    );
  }
  if (!lesson) {
    return (
      <main>
        <p role="status" aria-live="polite">
          Loading AI &amp; Software Architecture Signals…
        </p>
      </main>
    );
  }

  return (
    <main>
      <h1>{lesson.title}</h1>
      <p>{lesson.id} lab ready</p>
    </main>
  );
}
