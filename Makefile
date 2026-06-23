# Compiler
CXX = g++
# Compiler flags
CXXFLAGS = -std=c++14 -g -pthread -m64 -fopenmp -fomit-frame-pointer -funroll-loops -msse3 -O3
# Include directory for Gurobi header files

INCLUDES = -I/home/ling/opt/gurobi912/linux64/include
# Library directory for Gurobi libraries
LIBDIR = -L/home/ling/opt/gurobi912/linux64/lib
# Libraries to link against
LIBS = -lgurobi_c++ -lgurobi91 -lsfml-graphics -lsfml-window -lsfml-system -lX11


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
