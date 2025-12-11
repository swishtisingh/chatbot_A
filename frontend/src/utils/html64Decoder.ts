/**
 * Decode HTML64 format answers from Azure QnA
 * Matches the backend clean_qna_answer() function logic
 */
export function decodeHtml64(rawAnswer: string): string {
  if (!rawAnswer) {
    return "";
  }

  // Remove surrounding quotes if present
  let processed = rawAnswer.trim().replace(/^["']|["']$/g, "");

  // Check if it's HTML64 format
  if (processed.startsWith("HTML64:")) {
    try {
      const b64Content = processed.substring(7).trim(); // Remove "HTML64:" prefix
      // Decode base64 to binary string
      const binaryString = atob(b64Content);
      // Convert binary string to UTF-8
      const bytes = new Uint8Array(binaryString.length);
      for (let i = 0; i < binaryString.length; i++) {
        bytes[i] = binaryString.charCodeAt(i);
      }
      // Decode UTF-8 bytes to string
      const htmlStr = new TextDecoder('utf-8').decode(bytes);
      return htmlStr;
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

  // If it already contains HTML tags, return as-is
  if (processed.includes("<") && processed.includes(">")) {
    return processed;
  }

  // Otherwise return trimmed plain text
  return processed.trim();
}

