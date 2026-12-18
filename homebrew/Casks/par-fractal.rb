cask "par-fractal" do
arch arm: "aarch64", intel: "x86_64"

version "0.11.0"
sha256 arm:   "2cec7a00208bc8a683d09e84a0a48193e67d24b034deda66b7f97454014115e3",
       intel: "60b9cb7b129c23f4a28a361fb541afb1d5ba596307d7b59ef20a4e17463c5741"

url "https://github.com/paulrobello/par-fractal/releases/download/v#{version}/par-fractal-macos-#{arch}.zip"
name "par-fractal"
desc "Cross-platform GPU-accelerated fractal renderer with 2D and 3D support"
homepage "https://github.com/paulrobello/par-fractal"

depends_on macos: ">= :catalina"

livecheck do
  url :homepage
  strategy :github_latest
end

app "par-fractal.app"

zap trash: [
  "~/Library/Application Support/par-fractal",
  "~/Library/Preferences/com.paulrobello.par-fractal.plist",
  "~/Library/Saved Application State/com.paulrobello.par-fractal.savedState",
]
end
