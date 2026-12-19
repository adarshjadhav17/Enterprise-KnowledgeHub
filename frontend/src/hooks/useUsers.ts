import { useEffect, useState } from "react";
import type { UserProfile } from "../types";
import { API_BASE_URL } from "../config";

export function useUsers() {
  const [users, setUsers] = useState<UserProfile[]>([]);

  useEffect(() => {
    fetch(`${API_BASE_URL}/api/users`)
      .then((r) => r.json())
      .then((data) => setUsers(data.users ?? []))
      .catch(() => setUsers([]));
  }, []);

  return { users };
}
