import "./globals.css";

export const metadata = {
  title: "Accessible Media Transcriber",
  description: "Every word, heard.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
