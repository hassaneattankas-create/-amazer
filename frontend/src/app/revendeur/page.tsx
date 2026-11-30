import type { Metadata } from "next";

import { ResellerQueryClient } from "./ResellerQueryClient";

/** Variante ?u= (application mobile) : pas indexée, l'adresse officielle est /revendeur/{id}. */
export const metadata: Metadata = { robots: { index: false, follow: true } };

export default function Page() {
  return <ResellerQueryClient />;
}
