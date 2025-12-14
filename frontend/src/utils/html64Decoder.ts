/**
 * Decode HTML64 format answers from Azure QnA
 * Matches the backend clean_qna_answer() function logic
 */
export function decodeHtml64(rawAnswer: string): string {
  if (!rawAnswer) {
    return "";
  }

  // Best-effort base64 decoder. Returns decoded HTML/text when possible, otherwise null.
  const tryDecodeBase64 = (b64: string): string | null => {
    try {
      const binaryString = atob(b64);
      const bytes = new Uint8Array(binaryString.length);
      for (let i = 0; i < binaryString.length; i++) {
        bytes[i] = binaryString.charCodeAt(i);
      }
      const decoded = new TextDecoder("utf-8").decode(bytes);

      // Only accept if it looks like HTML or decoded text (avoid mangling plain strings)
      const htmlLike =
        decoded.includes("<") ||
        decoded.includes(">") ||
        decoded.includes("&");
      return htmlLike ? decoded : null;
    } catch (e) {
      console.error("Failed to decode base64:", e);
      return null;
    }
  };

  // Remove surrounding quotes if present
  let processed = rawAnswer.trim().replace(/^["']|["']$/g, "");

  // Check if it's HTML64 format
  if (processed.startsWith("HTML64:")) {
    try {
      const b64Content = processed.substring(7).trim(); // Remove "HTML64:" prefix
      const decoded = tryDecodeBase64(b64Content);
      if (decoded !== null) {
        return decoded;
      }
    } catch (e) {
      console.error("Failed to decode HTML64:", e);
      // Fallback: try simple atob + decodeURIComponent
      try {
        const b64Content = processed.substring(7).trim();
        const decoded = atob(b64Content);
        return decodeURIComponent(escape(decoded));
      } catch (e2) {
        console.error("Fallback decode also failed:", e2);
        return rawAnswer; // Return original on error
      }
    }
  }

  // Handle plain base64 answers without the HTML64 prefix
  const base64Pattern = /^[A-Za-z0-9+/=\s]+$/;
  if (
    processed.length > 8 && // avoid very short strings
    processed.length % 4 === 0 &&
    base64Pattern.test(processed)
  ) {
    const decoded = tryDecodeBase64(processed);
    if (decoded !== null) {
      return decoded;
    }
  }

  // If it already contains HTML tags, return as-is
  if (processed.includes("<") && processed.includes(">")) {
    return processed;
  }

  // Otherwise return trimmed plain text
  return processed.trim();
}
