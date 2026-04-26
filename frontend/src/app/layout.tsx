import type { Metadata } from 'next';
import { Source_Serif_4, Inter, JetBrains_Mono } from 'next/font/google';
import './globals.css';

const sourceSerif = Source_Serif_4({
  subsets: ['latin'],
  weight: ['400', '600'],
  variable: '--font-serif-loaded',
  display: 'swap',
});

const inter = Inter({
  subsets: ['latin'],
  weight: ['400', '500'],
  variable: '--font-sans-loaded',
  display: 'swap',
});

const jetbrains = JetBrains_Mono({
  subsets: ['latin'],
  weight: ['400'],
  variable: '--font-mono-loaded',
  display: 'swap',
});

export const metadata: Metadata = {
  title: 'borderline — a source-grounded reference for UK immigration rules',
  description:
    'Borderline retrieves the actual rules, statements of changes, and case law that govern UK immigration. Every claim is grounded in a specific dated source. If the corpus does not support an answer, Borderline says so.',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const fontVars = `${sourceSerif.variable} ${inter.variable} ${jetbrains.variable}`;
  return (
    <html lang="en" className={fontVars}>
      <body>{children}</body>
    </html>
  );
}
