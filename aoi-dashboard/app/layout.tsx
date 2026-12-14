import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Smart PCB AOI - Optical Inspection for CNC-Milled PCBs",
  description:
    "Reference-comparison AOI platform: locates and classifies copper defects on milled boards. DeepPCB 44000012 case study: 10/10 matched defects, mean IoU 0.757, ~141 ms per board.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
