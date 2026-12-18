cask "par-fractal" do
arch arm: "aarch64", intel: "x86_64"

version "0.11.0"
sha256 arm:   "959fcf26574acafe232e9984ceb4fe326da900e6ddb353c5d1bfae057fdddea5",
       intel: "0d9474345424725f453cc73d40d769de0200505d8178a5c3aad5b129a300cc9d"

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
