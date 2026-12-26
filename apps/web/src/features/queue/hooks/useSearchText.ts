import { useEffect, useEffectEvent, useState } from "react";

const PAUSE_MS = 300; // the server is asked once per word, not once per key

/** The text in the search box. It is ahead of the search in the address while somebody types, and
 * follows it when that is changed elsewhere, as by "Show them all". */
export function useSearchText(search: string, onSearch: (search: string) => void) {
  const [text, setText] = useState(search);
  const [seen, setSeen] = useState(search);
  const [sent, setSent] = useState(search);
  if (search !== seen) {
    setSeen(search);
    if (search !== sent) {
      setSent(search);
      setText(search);
    }
  }

  function send() {
    const wanted = text.trimStart();
    if (wanted === sent) return;
    setSent(wanted);
    onSearch(wanted);
  }

  // Each key starts the pause again. Whoever leaves the queue during it stays where they went.
  const sendNow = useEffectEvent(send);
  useEffect(() => {
    const pause = setTimeout(sendNow, PAUSE_MS);
    return () => clearTimeout(pause);
  }, [text]);

  return { text, setText, send };
}
