import type { Metadata } from "next";
import { BoutiquesClient } from "@/components/listing/BoutiquesClient";
import { prefetchStorefronts } from "@/lib/server-prefetch";

export const metadata: Metadata = {
  title: "Boutiques en ligne au Niger | AMAZER",
  description: "Toutes les boutiques AMAZER : commandez en ligne, payez par paiement mobile et faites-vous livrer.",
  alternates: { canonical: "/boutiques" },
};

/** La liste arrive avec la page (régénérée au plus chaque minute) : photos visibles plus vite. */
export default async function Page() {
  return <BoutiquesClient initial={await prefetchStorefronts({})} />;
}
