import type { Metadata } from "next";

import { ProductQueryClient } from "./ProductQueryClient";

/** Variante ?id= (application mobile) : pas indexée, l'adresse officielle est /product/{id}. */
export const metadata: Metadata = { robots: { index: false, follow: true } };

export default function Page() {
  return <ProductQueryClient />;
}
