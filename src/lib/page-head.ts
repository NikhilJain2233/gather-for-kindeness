/** Title and share-card tags for a page. Used in each route's head(). */
export function pageHead(title: string, description: string) {
  const fullTitle = `${title} · Blanket Run`;
  return {
    meta: [
      { title: fullTitle },
      { name: "description", content: description },
      { property: "og:title", content: fullTitle },
      { property: "og:description", content: description },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  };
}
