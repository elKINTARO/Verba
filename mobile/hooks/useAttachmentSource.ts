import { useEffect, useState } from "react";

import { attachmentSource } from "@/services/attachments";
import { getToken } from "@/services/token";

export function useAttachmentSource(id: string) {
  const [token, setToken] = useState<string | null | undefined>(undefined);

  useEffect(() => {
    let alive = true;
    getToken().then((value) => alive && setToken(value));
    return () => {
      alive = false;
    };
  }, []);

  return token === undefined ? null : attachmentSource(id, token);
}
