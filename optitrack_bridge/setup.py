from setuptools import setup
package_name = 'optitrack_bridge'
setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/launch', ['launch/optitrack.launch.py']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='Your Name',
    maintainer_email='you@example.com',
    description='NatNet --> ROS 2 bridge',
    license='TODO: License declaration',
    entry_points={
        'console_scripts': [
            'bridge = optitrack_bridge.bridge:main',
        ],
    },
)
