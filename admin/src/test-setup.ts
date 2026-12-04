import "@testing-library/jest-dom";

// jsdom doesn't implement object URLs, which image previews use
if (!URL.createObjectURL) {
  URL.createObjectURL = () => "blob:preview";
  URL.revokeObjectURL = () => {};
}
