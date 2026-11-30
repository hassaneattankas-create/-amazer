import type { Metadata } from "next";
import { PremiumClient } from "@/components/listing/PremiumClient";
import { prefetchStorefronts } from "@/lib/server-prefetch";

export const metadata: Metadata = {
  title: "Hôtels et services Premium | AMAZER",
  description: "Hôtels, entreprises et services Premium sur AMAZER : chambres, réservations et contacts au Niger.",
  alternates: { canonical: "/hotels" },
};

/** La liste arrive avec la page (régénérée au plus chaque minute) : photos visibles plus vite. */
export default async function Page() {
  return <PremiumClient initial={await prefetchStorefronts({ storefrontTier: "premium" })} />;
}
