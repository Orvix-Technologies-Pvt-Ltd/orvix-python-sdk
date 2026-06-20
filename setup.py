from setuptools import setup

with open("README.md", encoding="utf-8") as f:
    long_description = f.read()

setup(
    name="orvix-sdk",
    version="1.0.0",
    description=(
        "Official Python SDK for the Orvix REST & WebSocket Trading API — "
        "place orders, stream live market data, and manage positions."
    ),
    long_description=long_description,
    long_description_content_type="text/markdown",
    author="Orvix Technologies Pvt Ltd",
    author_email="support@orvixtech.com",
    url="https://orvixtech.com",
    project_urls={
        "Homepage": "https://github.com/Orvix-Technologies-Pvt-Ltd/orvix-python-sdk",
        "Repository": "https://github.com/Orvix-Technologies-Pvt-Ltd/orvix-python-sdk.git",
        "Bug Tracker": "https://github.com/Orvix-Technologies-Pvt-Ltd/orvix-python-sdk/issues",
        "Documentation": "https://github.com/Orvix-Technologies-Pvt-Ltd/orvix-python-sdk#readme",
    },
    packages=["orvix_sdk"],
    package_dir={"orvix_sdk": "src"},
    package_data={"orvix_sdk": ["config/endpoints.json"]},
    python_requires=">=3.8",
    install_requires=[
        "requests>=2.28.0",
        "websockets>=11.0",
        "python-dotenv>=1.0.0",
    ],
    keywords=[
        "orvix", "orvixtech", "trading", "algo-trading", "stock-market",
        "rest-api", "websocket", "nse", "bse", "mcx", "india", "broker", "fintech",
    ],
    classifiers=[
        "Development Status :: 5 - Production/Stable",
        "Intended Audience :: Developers",
        "Intended Audience :: Financial and Insurance Industry",
        "Topic :: Office/Business :: Financial",
        "Topic :: Software Development :: Libraries :: Python Modules",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Programming Language :: Python :: 3.13",
        "Operating System :: OS Independent",
    ],
)
