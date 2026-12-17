FROM retro-wine:bookworm
RUN dpkg --add-architecture i386 && apt-get update && \
    DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      libgl1:i386 libglx-mesa0:i386 libgl1-mesa-dri:i386 libglapi-mesa:i386 \
      mesa-utils && \
    rm -rf /var/lib/apt/lists/*
