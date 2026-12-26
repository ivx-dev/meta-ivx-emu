# In the image since the car takes one plugin alone (ivx-bundle). Its own Makefile leaves out go.bbclass's build flags, and with them the
# one that keeps the build machine's folders out of the program: BitBake's check (buildpaths) refuses it then, rightly.
export GOFLAGS = "-trimpath"
