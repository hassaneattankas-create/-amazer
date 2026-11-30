import type { Metadata } from "next";

import { ShopQueryClient } from "./ShopQueryClient";

/** Variante ?vendorId= (application mobile) : pas indexée, l'adresse officielle est /shop/{id}. */
export const metadata: Metadata = { robots: { index: false, follow: true } };

export default function Page() {
  return <ShopQueryClient />;
}
