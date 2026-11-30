import type { Metadata } from "next";
import { RestaurantClient } from "@/components/listing/RestaurantClient";
import { prefetchStorefronts } from "@/lib/server-prefetch";

export const metadata: Metadata = {
  title: "Restaurants et livraison de repas | AMAZER",
  description: "Commandez vos repas auprès des restaurants AMAZER, payez en ligne et faites-vous livrer.",
  alternates: { canonical: "/restaurant" },
};

/** La liste arrive avec la page (régénérée au plus chaque minute) : photos visibles plus vite. */
export default async function Page() {
  return <RestaurantClient initial={await prefetchStorefronts({ activityType: "restaurant" })} />;
}
