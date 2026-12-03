# Compiler
CXX = g++
# Compiler flags
CXXFLAGS = -std=c++17 -g -pthread -m64 -fopenmp -fomit-frame-pointer -funroll-loops -msse3 -O3
# Include directory for Gurobi header files

GUROBI_DIR ?= $(if $(GUROBI_HOME),$(GUROBI_HOME),$(CURDIR)/.deps/gurobi1303/linux64)
INCLUDES = -I$(GUROBI_DIR)/include
# Library directory for Gurobi libraries
LIBDIR = -L$(GUROBI_DIR)/lib -Wl,-rpath,$(GUROBI_DIR)/lib
# Libraries to link against
GUROBI_LIB ?= gurobi130
LIBS = -lgurobi_c++ -l$(GUROBI_LIB)

.DEFAULT_GOAL := all
# Preserve object files so subsequent builds are incremental.
.SECONDARY:


# Common Source files
COMMON_SRCS = $(wildcard src/*.cpp) 
# Common Object files
COMMON_OBJS = $(COMMON_SRCS:src/%.cpp=build/obj/%.o)
# Source Files Containing Mains
MAINS = $(wildcard src/mains/*.cpp)
MAINS_OBJS = $(MAINS:src/mains/%.cpp=build/obj/mains/%.o)
# Executable name
EXECS := $(MAINS:src/mains/%.cpp=build/bin/%.exe)
# TARGET = build/bin/exec
# Gcc/Clang will create these .d files containing dependencies.
DEP = $(COMMON_OBJS:%.o=%.d) $(MAINS_OBJS:%.o=%.d)


# all: $(TARGET)
all: $(EXECS)

# Default rule to build the executable
# $(TARGET): $(OBJS)
# 	$(CXX) $(CXXFLAGS) $(INCLUDES) $(LIBDIR) -o $@ $^ $(LIBS)

# Rules to build the executables
build/bin/%.exe: build/obj/mains/%.o $(COMMON_OBJS) | build/bin
	$(CXX) $(CXXFLAGS) $(INCLUDES) $(LIBDIR) -o $@ $^ $(LIBS)

-include $(DEP)

# Rule to compile source files into object files
build/obj/%.o: src/%.cpp | build/obj
	$(CXX) $(CXXFLAGS) -MMD $(INCLUDES) -c -o $@ $<

# Rule to compile main source files into object files
build/obj/mains/%.o: src/mains/%.cpp | build/obj/mains
	$(CXX) $(CXXFLAGS) -MMD $(INCLUDES) -c -o $@ $<

# Create directories if they don't exist
build/obj:
	mkdir -p build/obj

build/obj/mains:
	mkdir -p build/obj/mains

build/bin:
	mkdir -p build/bin

# Clean rule to remove object files and executable
clean:
	rm -f $(DEP) $(COMMON_OBJS) $(MAINS_OBJS) $(EXECS) 

# Phony targets
.PHONY: all clean

# Standalone streaming synthetic generator: no solver libraries required.
build/bin/generate_scalability_graph: scripts/generate_scalability_graph.cpp include/sparseSampling.h | build/bin
	g++ -std=c++17 -O3 -Wall -Wextra -o $@ $<

build/bin/validate_streamed_graph: scripts/validate_streamed_graph.cpp | build/bin
	g++ -std=c++17 -O3 -Wall -Wextra -o $@ $<

# Isolated RRP build: choose a fresh RRP_BUILD_DIR to preserve previous binaries.
# Section garbage collection excludes the unrelated algorithms in the existing
# shared CLI wrapper; this executable does not link or invoke a MILP solver.
RRP_BUILD_DIR ?= build/rrp-parallel
$(RRP_BUILD_DIR)/WRPNDRSParallel.exe: src/mains/WRPNDRSParallel.cpp src/simpleBaselines.cpp src/mpSetGraph.cpp src/algorithmWrappers.cpp $(wildcard include/*.h)
	mkdir -p $(RRP_BUILD_DIR)
	$(CXX) $(CXXFLAGS) -ffunction-sections -fdata-sections $(INCLUDES) \
		src/mains/WRPNDRSParallel.cpp src/simpleBaselines.cpp src/mpSetGraph.cpp src/algorithmWrappers.cpp \
		-Wl,--gc-sections -o $@

$(RRP_BUILD_DIR)/RRPNDRSParallel.exe: src/mains/RRPNDRSParallel.cpp src/simpleBaselines.cpp src/mpSetGraph.cpp src/algorithmWrappers.cpp $(wildcard include/*.h)
	mkdir -p $(RRP_BUILD_DIR)
	$(CXX) $(CXXFLAGS) -ffunction-sections -fdata-sections $(INCLUDES) \
		src/mains/RRPNDRSParallel.cpp src/simpleBaselines.cpp src/mpSetGraph.cpp src/algorithmWrappers.cpp \
		-Wl,--gc-sections -o $@

$(RRP_BUILD_DIR)/test_rrp_sort: scripts/test_rrp_sort.cpp src/simpleBaselines.cpp src/mpSetGraph.cpp $(wildcard include/*.h)
	mkdir -p $(RRP_BUILD_DIR)
	$(CXX) $(CXXFLAGS) -ffunction-sections -fdata-sections $(INCLUDES) \
		scripts/test_rrp_sort.cpp src/mpSetGraph.cpp -Wl,--gc-sections -o $@
