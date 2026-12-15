/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        // Amber primary palette (matches Quill brand)
        primary: {
          DEFAULT: '#DF6F2A',
          light: '#FDF0E4',
          hover: '#C55D1E',
          subtle: '#FDF6EF',
        },
        // Surface colors
        surface: {
          DEFAULT: '#FFFFFF',
          secondary: '#FAFAF8',
          tertiary: '#F5F5F3',
        },
        border: {
          DEFAULT: '#E5E5E0',
          subtle: '#EEEEEA',
        },
        text: {
          DEFAULT: '#1A1A1A',
          secondary: '#666666',
          tertiary: '#999999',
        },
      },
      borderRadius: {
        'xl': '12px',
        '2xl': '16px',
      },
      fontFamily: {
        sans: ['system-ui', '-apple-system', 'sans-serif'],
      },
      keyframes: {
        'fade-in': {
          '0%': { opacity: '0', transform: 'translateY(8px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
      },
      animation: {
        'fade-in': 'fade-in 0.2s ease-out',
      },
    },
  },
  plugins: [],
}
