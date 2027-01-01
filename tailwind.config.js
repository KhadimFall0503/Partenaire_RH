/** @type {import('tailwindcss').Config} */
module.exports = {
  content: [
    "./pages/templates/**/*.html",
    "./templates/**/*.html",
    "./pages/**/*.py",
  ],
  theme: {
    extend: {
      colors: {
        bordeaux: { DEFAULT: "#7A1F3D", fonce: "#5E1730", pale: "#F3E6EA" },
        ivoire: { DEFAULT: "#FAF6EE", fonce: "#F2ECE1" },
        gris: { DEFAULT: "#4A4D52", clair: "#6B7076" },
        ligne: "#E3DCD0",
        encre: "#2B2A29",
      },
      fontFamily: {
        titre: ["Poppins", "sans-serif"],
        sans: ["Inter", "sans-serif"],
      },
    },
  },
  plugins: [],
};
