# All paths are relative to the archived source root. No registry outputs.
variable "BUILD_TAG" { default = "candidate" }
variable "SOURCE_DATE_EPOCH" { default = "1577836800" }

group "default" {
  targets = ["wheel", "controller", "network"]
}

target "tui" {
  context = "strix/interface/tui"
  dockerfile = "../../../supply_chain/Dockerfile.tui"
}

target "viewer" {
  context = "strix/interface/viewer/frontend"
  dockerfile = "../../../../supply_chain/Dockerfile.viewer"
}

target "wheel" {
  context = "."
  dockerfile = "supply_chain/Dockerfile.wheel"
  contexts = { local_tui = "target:tui", local_viewer = "target:viewer" }
  args = {
    SOURCE_DATE_EPOCH = SOURCE_DATE_EPOCH
  }
  output = ["type=local,dest=build/${BUILD_TAG}"]
}

target "package" {
  context = "."
  dockerfile = "supply_chain/Dockerfile.package"
  contexts = { local_wheel = "target:wheel" }
}

target "controller" {
  context = "containers/boundary"
  dockerfile = "Dockerfile.controller"
  contexts = { local_package = "target:package" }
  tags = ["strix-controller:${BUILD_TAG}"]
  output = ["type=docker"]
}

target "network" {
  context = "containers/boundary"
  dockerfile = "Dockerfile.network"
  tags = ["strix-network:${BUILD_TAG}"]
  output = ["type=docker"]
}
