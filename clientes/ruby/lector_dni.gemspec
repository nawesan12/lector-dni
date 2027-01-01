Gem::Specification.new do |s|
  s.name        = "lector_dni"
  s.version     = "0.5.0"
  s.summary     = "Cliente Ruby del lector de DNI argentino (PDF417 + MRZ + OCR)."
  s.description = "Lee el DNI argentino desde fotos del frente y el dorso con la API de lector-dni. Sin dependencias."
  s.authors     = ["nawesan12"]
  s.homepage    = "https://github.com/nawesan12/lector-dni"
  s.license     = "MIT"
  s.files       = Dir["lib/**/*.rb"] + ["README.md"]
  s.required_ruby_version = ">= 2.6"
end
