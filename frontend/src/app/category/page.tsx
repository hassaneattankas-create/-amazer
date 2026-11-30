import type { Metadata } from "next";

import { CategoryQueryClient } from "./CategoryQueryClient";

/** Variante ?slug= (application mobile) : pas indexée, l'adresse officielle est /category/{slug}. */
export const metadata: Metadata = { robots: { index: false, follow: true } };

export default function Page() {
  return <CategoryQueryClient />;
}
